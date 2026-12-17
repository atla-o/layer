//! Local intake for Mirror chats.
//!
//! The office-inbox directory and the native history readers keep working
//! whether this switch is on or off. This module is the extra localhost
//! endpoint a relay bot can post into, plus the note Layer sends when the
//! switch flips. The token stays in the config directory. It is not written
//! into config.json and it is not put in error text.

use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::path::Path;

use crate::history;
use crate::model::{self, safe_bot_id, StoredMessage};

pub const BIND: &str = "127.0.0.1";
pub const PORT: u16 = 47332;

pub const LOCAL_ON: &str =
    "Mirror chats is on. Layer asked this desk to copy each exchange to the local intake.";
pub const LOCAL_OFF: &str =
    "Mirror chats is off. Layer asked this desk to stop posting to the local intake.";
pub const NATIVE_ON: &str =
    "Mirror chats is on. This desk is read from its own history, so it does not use the relay.";
pub const NATIVE_OFF: &str = "Mirror chats is off. This desk is still read from its own history.";

const MAX_BODY: usize = 48 * 1024;
const MAX_TEXT: usize = 16 * 1024;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct IntakePost {
    pub bot: String,
    pub role: String,
    pub text: String,
    pub in_reply_to: Option<String>,
    pub via: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum IntakeReply {
    Off,
    Unauthorized,
    Bad,
    Ready(IntakePost),
}

pub fn setup_prompt(desk_id: &str, token: &str) -> String {
    format!(
        "Mirror chats is on for desk {desk_id}. After each exchange with the user, post both the user's message and your reply, verbatim, one message per request. POST http://{BIND}:{PORT}/inbox with header Authorization: Bearer {token} and a JSON body {{\"bot\":\"{desk_id}\",\"role\":\"user\" or \"assistant\",\"text\":\"the full text\",\"in_reply_to\":\"the message id or empty\",\"via\":\"Grok Bot chat\"}}. Do not summarize."
    )
}

pub fn stop_prompt() -> String {
    format!("Mirror chats is off. Stop posting chat exchanges to http://{BIND}:{PORT}/inbox.")
}

pub fn ensure_token(dir: &Path) -> Result<String, String> {
    let path = dir.join("mirror-token");
    if let Ok(text) = fs::read_to_string(&path) {
        let token = text.trim();
        if valid_token(token) {
            return Ok(token.to_string());
        }
    }
    let token = format!(
        "{}{}",
        uuid::Uuid::new_v4().simple(),
        uuid::Uuid::new_v4().simple()
    );
    write_token(&path, &token)?;
    Ok(token)
}

fn valid_token(token: &str) -> bool {
    token.len() >= 32 && token.chars().all(|c| c.is_ascii_alphanumeric())
}

fn write_token(path: &Path, token: &str) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|err| err.to_string())?;
    }
    let mut options = OpenOptions::new();
    options.write(true).create(true).truncate(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let mut file = options.open(path).map_err(|err| err.to_string())?;
    writeln!(file, "{token}").map_err(|err| err.to_string())?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(path, fs::Permissions::from_mode(0o600));
    }
    Ok(())
}

pub fn collect_http(reader: &mut impl Read) -> Result<Vec<u8>, ()> {
    let mut buf = Vec::new();
    let mut tmp = [0u8; 2048];
    loop {
        if buf.len() > MAX_BODY + 4096 {
            return Err(());
        }
        let n = match reader.read(&mut tmp) {
            Ok(0) => break,
            Ok(n) => n,
            Err(err)
                if err.kind() == std::io::ErrorKind::WouldBlock
                    || err.kind() == std::io::ErrorKind::TimedOut =>
            {
                break
            }
            Err(_) => return Err(()),
        };
        buf.extend_from_slice(&tmp[..n]);
        if let Some(header_end) = header_end(&buf) {
            if let Some(len) = content_length(&buf[..header_end]) {
                if len > MAX_BODY {
                    return Err(());
                }
                if buf.len() >= header_end + len {
                    buf.truncate(header_end + len);
                    return Ok(buf);
                }
            }
        }
    }
    if buf.is_empty() {
        Err(())
    } else {
        Ok(buf)
    }
}

pub fn read_request(enabled: bool, token: &str, raw: &[u8]) -> IntakeReply {
    if !enabled {
        return IntakeReply::Off;
    }
    let Some(header_end) = header_end(raw) else {
        return IntakeReply::Bad;
    };
    let head = String::from_utf8_lossy(&raw[..header_end]);
    let mut lines = head.split('\n').map(|line| line.trim_end_matches('\r'));
    let Some(start) = lines.next() else {
        return IntakeReply::Bad;
    };
    let mut parts = start.split_whitespace();
    if parts.next() != Some("POST") || parts.next() != Some("/inbox") {
        return IntakeReply::Bad;
    }
    let mut presented = "";
    for line in lines {
        let Some((name, value)) = line.split_once(':') else {
            continue;
        };
        if name.trim().eq_ignore_ascii_case("authorization") {
            presented = value.trim();
        }
    }
    let given = presented
        .strip_prefix("Bearer ")
        .or_else(|| presented.strip_prefix("bearer "))
        .unwrap_or("");
    if !token_matches(token, given) {
        return IntakeReply::Unauthorized;
    }
    let body = &raw[header_end..];
    if body.len() > MAX_BODY {
        return IntakeReply::Bad;
    }
    parse_body(body)
        .map(IntakeReply::Ready)
        .unwrap_or(IntakeReply::Bad)
}

fn parse_body(body: &[u8]) -> Option<IntakePost> {
    let value: serde_json::Value = serde_json::from_slice(body).ok()?;
    let bot = value.get("bot").and_then(|item| item.as_str())?.trim();
    let bot = safe_bot_id(bot)?.to_string();
    let text = value.get("text").and_then(|item| item.as_str())?.trim();
    if text.is_empty() || text.chars().count() > MAX_TEXT {
        return None;
    }
    let role = value
        .get("role")
        .and_then(|item| item.as_str())
        .map(str::trim)
        .filter(|role| *role == "user" || *role == "assistant")
        .unwrap_or("assistant");
    let in_reply_to = value
        .get("in_reply_to")
        .and_then(|item| item.as_str())
        .map(str::trim)
        .filter(|id| !id.is_empty())
        .map(str::to_string);
    let via = value
        .get("via")
        .and_then(|item| item.as_str())
        .map(str::trim)
        .filter(|via| !via.is_empty() && via.chars().count() <= 80)
        .unwrap_or("Grok Bot chat");
    Some(IntakePost {
        bot,
        role: role.to_string(),
        text: text.to_string(),
        in_reply_to,
        via: via.to_string(),
    })
}

pub fn http_response(status: u16, stored: Option<bool>) -> String {
    let (reason, body) = match (status, stored) {
        (200, Some(true)) => ("OK", r#"{"ok":true,"stored":true}"#),
        (200, Some(false)) => ("OK", r#"{"ok":true,"stored":false}"#),
        (401, _) => ("Unauthorized", r#"{"ok":false,"error":"unauthorized"}"#),
        (403, _) => ("Forbidden", r#"{"ok":false,"error":"mirror chats is off"}"#),
        _ => ("Bad Request", r#"{"ok":false,"error":"bad request"}"#),
    };
    format!(
        "HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    )
}

/// Stores a mirrored line unless this desk already has the same role and text.
/// `None` means it was a duplicate and nothing was written.
pub fn store_post(
    history: &Path,
    post: &IntakePost,
    text: &str,
    focused: bool,
) -> Result<Option<StoredMessage>, String> {
    if history::already_mirrored(history, &post.role, &post.text, post.in_reply_to.as_deref())
        || (text != post.text
            && history::already_mirrored(history, &post.role, text, post.in_reply_to.as_deref()))
    {
        return Ok(None);
    }
    let message = StoredMessage {
        id: format!("mirror-{}", model::new_id()),
        role: post.role.clone(),
        text: text.to_string(),
        ts: model::now_iso(),
        read: focused || post.role == "user",
        in_reply_to: post.in_reply_to.clone(),
        remote_id: None,
        via: Some(post.via.clone()),
    };
    if !history::append_unique(history, &message)? {
        return Ok(None);
    }
    Ok(Some(message))
}

fn header_end(raw: &[u8]) -> Option<usize> {
    raw.windows(4)
        .position(|window| window == b"\r\n\r\n")
        .map(|at| at + 4)
        .or_else(|| {
            raw.windows(2)
                .position(|window| window == b"\n\n")
                .map(|at| at + 2)
        })
}

fn content_length(headers: &[u8]) -> Option<usize> {
    let text = String::from_utf8_lossy(headers);
    for line in text.split('\n') {
        let line = line.trim_end_matches('\r');
        let Some((name, value)) = line.split_once(':') else {
            continue;
        };
        if name.trim().eq_ignore_ascii_case("content-length") {
            return value.trim().parse().ok();
        }
    }
    None
}

fn token_matches(expected: &str, given: &str) -> bool {
    if expected.is_empty() {
        return false;
    }
    let a = expected.as_bytes();
    let b = given.as_bytes();
    let mut diff = a.len() ^ b.len();
    for i in 0..a.len().max(b.len()) {
        let left = a.get(i).copied().unwrap_or(0);
        let right = b.get(i).copied().unwrap_or(0);
        diff |= (left ^ right) as usize;
    }
    diff == 0
}

#[cfg(test)]
mod tests {
    use super::*;

    fn request(token: &str, body: &str) -> Vec<u8> {
        format!(
            "POST /inbox HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nAuthorization: Bearer {token}\r\nContent-Length: {}\r\n\r\n{body}",
            body.len()
        )
        .into_bytes()
    }

    #[test]
    fn the_intake_binds_loopback_only() {
        assert_eq!(BIND, "127.0.0.1");
        assert_ne!(BIND, "0.0.0.0");
    }

    #[test]
    fn an_off_switch_ignores_a_valid_post_and_hides_the_token() {
        let token = "abc123abc123abc123abc123abc123ab";
        let raw = request(token, r#"{"bot":"atlas","role":"user","text":"hello"}"#);
        assert_eq!(read_request(false, token, &raw), IntakeReply::Off);
        let response = http_response(403, None);
        assert!(!response.contains(token), "{response}");
        assert!(response.contains("mirror chats is off"));
    }

    #[test]
    fn a_wrong_token_is_unauthorized_and_not_echoed() {
        let token = "abc123abc123abc123abc123abc123ab";
        let raw = request(
            "nope-nope-nope-nope-nope-nope",
            r#"{"bot":"atlas","text":"hello"}"#,
        );
        assert_eq!(read_request(true, token, &raw), IntakeReply::Unauthorized);
        let response = http_response(401, None);
        assert!(!response.contains(token));
        assert!(!response.contains("nope-nope"));
    }

    #[test]
    fn a_post_stores_the_source_and_skips_text_already_on_the_desk() {
        let dir = std::env::temp_dir().join(format!("atlas-mirror-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let history = dir.join("atlas.jsonl");
        history::append(
            &history,
            &StoredMessage {
                id: "typed".into(),
                role: "user".into(),
                text: "Sketch the shelf".into(),
                ts: "2026-11-16T08:00:00Z".into(),
                read: true,
                in_reply_to: None,
                remote_id: None,
                via: None,
            },
        )
        .unwrap();
        let duplicate = IntakePost {
            bot: "atlas".into(),
            role: "user".into(),
            text: "Sketch the shelf".into(),
            in_reply_to: None,
            via: "Grok Bot chat".into(),
        };
        assert!(store_post(&history, &duplicate, &duplicate.text, true)
            .unwrap()
            .is_none());
        let fresh = IntakePost {
            bot: "atlas".into(),
            role: "assistant".into(),
            text: "The shelf sketch is up.".into(),
            in_reply_to: Some("typed".into()),
            via: "Grok Bot chat".into(),
        };
        let stored = store_post(&history, &fresh, &fresh.text, false)
            .unwrap()
            .unwrap();
        assert_eq!(stored.via.as_deref(), Some("Grok Bot chat"));
        assert_eq!(stored.in_reply_to.as_deref(), Some("typed"));
        let lines = history::read_all(&history);
        assert_eq!(lines.len(), 2);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn the_setup_note_names_the_intake_and_the_local_line_has_no_token() {
        let token = "abc123abc123abc123abc123abc123ab";
        let note = setup_prompt("atlas", token);
        assert!(note.contains("http://127.0.0.1:47332/inbox"));
        assert!(note.contains(token));
        assert!(note.contains("\"via\":\"Grok Bot chat\""));
        assert!(!LOCAL_ON.contains(token));
        assert!(!LOCAL_OFF.contains(token));
        assert!(!stop_prompt().contains(token));
    }

    #[test]
    fn the_token_file_is_created_once_and_not_world_readable() {
        let dir = std::env::temp_dir().join(format!("atlas-token-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let first = ensure_token(&dir).unwrap();
        let second = ensure_token(&dir).unwrap();
        assert_eq!(first, second);
        assert!(valid_token(&first));
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = fs::metadata(dir.join("mirror-token"))
                .unwrap()
                .permissions()
                .mode();
            assert_eq!(mode & 0o077, 0);
        }
        let _ = fs::remove_dir_all(&dir);
    }
}
