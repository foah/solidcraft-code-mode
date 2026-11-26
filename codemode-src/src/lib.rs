wit_bindgen::generate!({ path: "wit", world: "command-plugin" });

use boa_engine::context::{time::FixedClock, ContextBuilder};
use boa_engine::vm::SourcePath;
use boa_engine::{js_string, Context, JsResult, JsValue, NativeFunction, Source};
use craft::plugin::{commands, control};
use craft::plugin::types::{FieldFailure, PluginError};
use exports::craft::plugin::entry::Guest;
use serde_json::{json, Value};
use std::path::Path;

struct Plugin;

const PRELUDE: &str = include_str!("prelude.js");
/// The manifest's command ids (`runtime.commands`), for `help()` in the prelude.
const COMMANDS: &str = include_str!("../../tools/commands.txt");

/// The one native function: run a SolidCraft command, JSON text in and out, in the envelope
/// {ok, value} | {ok: false, error}. A failed command fails the whole plugin call anyway (the
/// host records it and rolls back), so the error envelope only carries the message to the script.
fn sc_call(_this: &JsValue, args: &[JsValue], ctx: &mut Context) -> JsResult<JsValue> {
    let text = |i: usize, ctx: &mut Context| -> JsResult<Option<String>> {
        args.get(i).map(|v| v.to_string(ctx).map(|s| s.to_std_string_escaped())).transpose()
    };
    let id = text(0, ctx)?.unwrap_or_default();
    let a = text(1, ctx)?.unwrap_or_else(|| "{}".into());
    let env = match commands::run(&id, &a) {
        Ok(v) => format!(r#"{{"ok":true,"value":{v}}}"#),
        Err(e) => json!({"ok": false, "error": describe(&e)}).to_string(),
    };
    Ok(JsValue::from(boa_engine::JsString::from(env.as_str())))
}

/// The line of the innermost script frame that is running (the call site of the vocabulary function).
fn script_line(ctx: &Context) -> Option<u32> {
    ctx.stack_trace().find_map(|frame| {
        let at = frame.position();
        matches!(&at.path, SourcePath::Path(p) if p.as_ref() == Path::new("script")).then(|| at.position.map(|p| p.line_number())).flatten()
    })
}

/// `__sc_progress(fraction, name, count)`: the progress of a long job, shown as the operation's row in the app.
/// One host call; only `run` calls it (it is a job), at most once per command.
fn sc_progress(_this: &JsValue, args: &[JsValue], ctx: &mut Context) -> JsResult<JsValue> {
    let fraction = args.first().map(|v| v.to_number(ctx)).transpose()?.unwrap_or(0.0).clamp(0.0, 1.0);
    let what = args.get(1).map(|v| v.to_string(ctx).map(|s| s.to_std_string_escaped())).transpose()?.unwrap_or_default();
    let count = args.get(2).map(|v| v.to_u32(ctx)).transpose()?.unwrap_or(0);
    let message = match script_line(ctx) {
        Some(n) => format!("{what}, line {n} (command {count})"),
        None => format!("{what} (command {count})"),
    };
    control::progress(fraction as f32, &message.chars().take(200).collect::<String>());
    Ok(JsValue::undefined())
}

fn describe(e: &PluginError) -> String {
    match e {
        PluginError::CommandFailed(f) => format!("{}: {}", f.command, f.reason),
        PluginError::PermissionDenied(p) => format!("not allowed: {p}"),
        other => format!("{other:?}"),
    }
}

fn context() -> Result<Context, String> {
    let mut ctx = ContextBuilder::default().clock(std::rc::Rc::new(FixedClock::from_millis(0))).build().map_err(|e| e.to_string())?;
    ctx.register_global_callable(js_string!("__sc_call"), 2, NativeFunction::from_fn_ptr(sc_call)).map_err(|e| e.to_string())?;
    ctx.register_global_callable(js_string!("__sc_progress"), 3, NativeFunction::from_fn_ptr(sc_progress)).map_err(|e| e.to_string())?;
    let ids: Vec<&str> = COMMANDS.split_whitespace().collect();
    let list = format!("var __COMMANDS = {};", serde_json::to_string(&ids).map_err(|e| e.to_string())?);
    ctx.eval(Source::from_bytes(list.as_bytes())).map_err(|e| format!("prelude: {e}"))?;
    ctx.eval(Source::from_bytes(PRELUDE).with_path(Path::new("prelude"))).map_err(|e| format!("prelude: {e}"))?;
    Ok(ctx)
}

const UNDONE: &str = "Nothing was changed: any error undoes the whole script. Fix it and run all of it again.";

/// "line N: message" from a Boa error and its backtrace (the innermost script frame that has a
/// line), plus a hint for an undefined name.
fn script_error(e: impl std::fmt::Display, code: &str, ctx: &mut Context) -> String {
    let full = e.to_string();
    let mut lines = full.lines();
    let mut msg = lines.next().unwrap_or_default().to_string();
    if let Some(i) = msg.find(" (prelude:") {
        msg.truncate(i);
    }
    let line = lines
        .filter_map(|l| l.split("(script:").nth(1))
        .filter_map(|r| r.split(':').next())
        .find(|n| n.parse::<u32>().is_ok())
        .map(str::to_string);
    let undefined = msg.strip_prefix("ReferenceError: ").and_then(|m| m.strip_suffix(" is not defined"));
    // Boa 0.21 places a ReferenceError at the instruction before the name (often the line
    // before, or nowhere): use the first line that names it instead.
    let line = undefined.and_then(|name| first_use(code, name)).map(|n| n.to_string()).or(line);
    let mut out = if let Some(n) = line { format!("line {n}: {msg}") } else { msg.clone() };
    if let Some(name) = undefined {
        out.push_str(&name_hint(name, ctx));
    }
    format!("{out}\n{UNDONE}")
}

fn first_use(code: &str, name: &str) -> Option<usize> {
    let word = |c: char| c.is_alphanumeric() || c == '_' || c == '$';
    code.lines().position(|l| {
        l.match_indices(name).any(|(i, _)| {
            !l[..i].ends_with(word) && !l[i + name.len()..].starts_with(word) && !l[..i].ends_with('.') && !l[..i].ends_with(['\'', '"'])
        })
    })
    .map(|i| i + 1)
}

fn name_hint(name: &str, ctx: &mut Context) -> String {
    let is_body = ctx
        .eval(Source::from_bytes("JSON.stringify(bodies())"))
        .ok()
        .and_then(|v| v.as_string().map(|s| s.to_std_string_escaped()))
        .and_then(|s| serde_json::from_str::<Vec<String>>(&s).ok())
        .is_some_and(|b| b.iter().any(|b| b == name));
    if is_body {
        format!("\nhint: {name} is a body name, so quote it: '{name}'. Variables do not carry over between runs; body names do.")
    } else {
        format!("\nhint: {name} is not defined in this script. Each run starts with fresh variables: define it again, or name a body in quotes.")
    }
}

fn to_lines(v: JsValue, ctx: &mut Context) -> Result<Value, String> {
    v.to_json(ctx).map_err(|e| e.to_string()).map(|v| v.unwrap_or(Value::Null))
}

fn run_script(code: &str) -> Result<Value, String> {
    let mut ctx = context()?;
    ctx.eval(Source::from_bytes("__begin(true)")).map_err(|e| format!("prelude: {e}"))?;
    let v = match ctx.eval(Source::from_bytes(code).with_path(Path::new("script"))) {
        Ok(v) => v,
        Err(e) => return Err(script_error(e, code, &mut ctx)),
    };
    let end = ctx.global_object().get(js_string!("__end"), &mut ctx).map_err(|e| e.to_string())?;
    let end = end.as_callable().ok_or("prelude: no __end")?;
    let reply = match end.call(&JsValue::undefined(), &[v], &mut ctx) {
        Ok(r) => r,
        Err(e) => return Err(script_error(e, code, &mut ctx)),
    };
    to_lines(reply, &mut ctx)
}

fn design() -> Result<Value, String> {
    let mut ctx = context()?;
    let v = ctx.eval(Source::from_bytes("__design()")).map_err(|e| format!("design: {e}"))?;
    to_lines(v, &mut ctx)
}

fn new_design(name: Option<&str>) -> Result<Value, String> {
    let mut ctx = context()?;
    let arg = serde_json::to_string(&name).map_err(|e| e.to_string())?;
    let v = ctx.eval(Source::from_bytes(&format!("__new({arg})"))).map_err(|e| format!("new: {e}"))?;
    to_lines(v, &mut ctx)
}

impl Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        let params: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        let reply = match entry.as_str() {
            "run" => {
                let code = params["code"].as_str().ok_or_else(|| invalid("code", "run needs the script in `code`"))?;
                run_script(code).map_err(|e| invalid("code", e))?
            }
            "new" => new_design(params["name"].as_str()).map_err(|e| invalid("name", e))?,
            "design" => design().map_err(|e| invalid("design", e))?,
            _ => return Err(invalid("entry", format!("no entry `{entry}`"))),
        };
        Ok(reply.to_string())
    }
}

fn invalid(field: &str, reason: impl ToString) -> PluginError {
    PluginError::InvalidInput(FieldFailure { field: field.into(), reason: reason.to_string() })
}

export!(Plugin);

// The sandbox gives no entropy. Boa seeds hash maps and Math.random from here; fixed bytes make
// scripts deterministic, which suits CAD scripts and is not meant for anything security related.
#[no_mangle]
unsafe extern "Rust" fn __getrandom_v03_custom(dest: *mut u8, len: usize) -> Result<(), getrandom::Error> {
    for i in 0..len {
        *dest.add(i) = (i as u8).wrapping_mul(31).wrapping_add(7);
    }
    Ok(())
}
