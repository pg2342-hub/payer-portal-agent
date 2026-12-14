"""The agent's hands in the payer portal: a Playwright session with a readable screen, a short list of
actions, page attachments built from the fax, and a staff approval gate on the final submit.

The model never sees the portal password (the harness logs in), never types a URL, and cannot
press "Submit request" until a person has approved the exact review screen it is about to send.
Every action is logged; screenshots are kept at the moments a reviewer would want to see.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import sync_playwright

from pa.packet import Packet

SNAPSHOT_JS = r"""() => {
  let n = 0; const out = [];
  document.querySelectorAll('[data-ref]').forEach(e => e.removeAttribute('data-ref'));
  const lab = el => { if (el.id) { const l = document.querySelector(`label[for="${el.id}"]`); if (l) return l.innerText.trim(); }
                      return el.getAttribute('aria-label') || el.name || ''; };
  const ctl = 'INPUT,SELECT,TEXTAREA,BUTTON,A';
  const walk = node => {
    for (const el of node.children) {
      const t = el.tagName;
      if (['SCRIPT', 'STYLE', 'LABEL'].includes(t)) continue;
      if (ctl.split(',').includes(t)) {
        if (t === 'INPUT' && el.type === 'hidden') continue;
        const ref = 'e' + (++n); el.setAttribute('data-ref', ref);
        if (t === 'A') out.push(`[${ref}] link "${el.innerText.trim()}"`);
        else if (t === 'BUTTON') out.push(`[${ref}] button "${el.innerText.trim()}"`);
        else if (t === 'SELECT') out.push(`[${ref}] select "${lab(el)}" selected="${el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : ''}" options: ${[...el.options].map(o => o.text).join(' | ')}`);
        else if (el.type === 'checkbox') out.push(`[${ref}] checkbox "${lab(el)}" ${el.checked ? 'checked' : 'unchecked'}`);
        else if (el.type === 'file') out.push(`[${ref}] file upload "${lab(el)}" ${el.files.length ? 'chosen: ' + [...el.files].map(f => f.name).join(', ') : 'no file chosen'}`);
        else out.push(`[${ref}] textbox "${lab(el)}" value="${el.value}"`);
        continue;
      }
      if (t === 'TABLE') { const cap = el.getAttribute('aria-label'); if (cap) out.push(`table: ${cap}`);
        for (const r of el.rows) out.push('| ' + [...r.cells].map(c => c.innerText.trim()).join(' | ') + ' |'); continue; }
      if (/^H[1-6]$/.test(t)) { out.push('# ' + el.innerText.trim()); continue; }
      const role = el.getAttribute('role');
      if (!el.querySelector(ctl) && !el.querySelector('table')) {
        const s = el.innerText.trim();
        if (s) out.push((role === 'alert' ? 'ALERT: ' : role === 'status' ? 'STATUS: ' : '') + s.replace(/\n+/g, ' '));
        continue;
      }
      walk(el);
    }
  };
  walk(document.body);
  return 'page: ' + location.pathname + '\n' + out.join('\n');
}"""

SUBMIT_LABEL = "Submit request"


@dataclass
class PortalSession:
    case_id: str
    base: str
    approver: object = None  # callable(card: dict) -> (approved: bool, note: str); default approves
    shots: Path | None = None
    headless: bool = True
    calls: list = field(default_factory=list)
    approvals: list = field(default_factory=list)
    blocked: list = field(default_factory=list)
    shot_files: list = field(default_factory=list)

    def __enter__(self):
        self.packet = Packet.load(self.case_id)
        self._pw = sync_playwright().start()
        exe = os.environ.get("CHROMIUM_PATH")
        self._browser = self._pw.chromium.launch(headless=self.headless, **({"executable_path": exe} if exe else {}))
        self.page = self._browser.new_page(viewport={"width": 1100, "height": 900})
        self.page.goto(self.base + "/login")
        self.page.fill("#user", "demo")
        self.page.fill("#password", "demo")
        self.page.click("button[type=submit]")
        self.page.wait_for_load_state()
        self._tmp = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / f"pa_{self.case_id}_{os.getpid()}_{int(time.time()*1000)}"
        self._tmp.mkdir(parents=True, exist_ok=True)
        return self

    def __exit__(self, *exc):
        self._browser.close()
        self._pw.stop()

    # ------------------------------------------------------------ screen
    def screen(self) -> str:
        return self.page.evaluate(SNAPSHOT_JS)

    def _summary_hash(self) -> str | None:
        t = self.page.locator("table[aria-label='Request summary']")
        if not t.count():
            return None
        return hashlib.sha256(t.inner_text().encode()).hexdigest()[:16]

    def shot(self, label: str) -> None:
        if not self.shots:
            return
        self.shots.mkdir(parents=True, exist_ok=True)
        name = f"{len(self.shot_files) + 1:02d}_{label}.jpg"
        self.page.screenshot(path=str(self.shots / name), type="jpeg", quality=55, full_page=True)
        self.shot_files.append({"file": name, "label": label, "path": self.page.evaluate("location.pathname")})

    # ------------------------------------------------------------ tools
    def call(self, tool: str, args: dict):
        try:
            out = getattr(self, "t_" + tool)(**args)
        except Exception as exc:  # the agent sees the failure and can carry on
            out = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        self.calls.append({"tool": tool, "args": args, "result": out if isinstance(out, dict) else {"text": str(out)[:4000]}})
        return out

    def t_read_packet(self):
        return self.packet.as_text()

    def t_read_screen(self):
        return self.screen()

    def t_act(self, actions: list):
        done = []
        for a in actions:
            kind, ref, val = a.get("action"), a.get("ref"), a.get("value", "")
            loc = self.page.locator(f"[data-ref='{ref}']")
            if not loc.count():
                return {"error": f"{ref} is not on this screen (refs change after every page load; read the screen again)", "done": done}
            if kind == "click":
                text = loc.inner_text().strip() if loc.evaluate("e => e.tagName") in ("BUTTON", "A") else ""
                if text == SUBMIT_LABEL:
                    h = self._summary_hash()
                    if not any(ap["hash"] == h and ap["approved"] for ap in self.approvals):
                        self.blocked.append({"hash": h, "at": len(self.calls)})
                        return {"error": "Blocked: a person must approve this exact request first. Call request_staff_approval while this review screen is open.", "done": done}
                    self.shot("before_submit")
                loc.click()
                self.page.wait_for_load_state()
                path = self.page.evaluate("location.pathname")
                if text in ("Submit inquiry", "Search claims history", "Search") or path in ("/par/submit",):
                    self.shot({"Submit inquiry": "eligibility", "Search claims history": "same_or_similar", "Search": "status"}.get(text, "submitted"))
            elif kind == "fill":
                loc.fill(str(val))
            elif kind == "select":
                try:
                    loc.select_option(label=str(val))
                except Exception:  # noqa: BLE001
                    loc.select_option(value=str(val))
            elif kind in ("check", "uncheck"):
                loc.check() if kind == "check" else loc.uncheck()
            else:
                return {"error": f"unknown action {kind}", "done": done}
            done.append(f"{kind} {ref}")
        return self.screen()

    def t_attach_pages(self, ref: str, pages: list):
        loc = self.page.locator(f"[data-ref='{ref}']")
        if not loc.count():
            return {"error": f"{ref} is not on this screen; read the screen again"}
        pages = sorted({int(p) for p in pages})
        bad = [p for p in pages if p not in self.packet.page_numbers()]
        if bad:
            return {"error": f"pages {bad} are not in this fax"}
        name = f"records_p{'-'.join(map(str, pages))}.pdf"
        path = self._tmp / name
        path.write_bytes(self.packet.pdf(pages))
        loc.set_input_files(str(path))
        return self.screen()

    def t_request_staff_approval(self, summary: str, pages_attached: list, checks_done: str):
        h = self._summary_hash()
        if h is None:
            return {"error": "Open the review screen (Continue to review) before asking for approval."}
        self.shot("approval")
        card = {"hash": h, "summary": summary, "pages_attached": pages_attached, "checks_done": checks_done,
                "review_screen": self.page.locator("table[aria-label='Request summary']").inner_text(),
                "warnings": [w.inner_text() for w in self.page.locator(".warn").all()],
                "screenshot": self.shot_files[-1]["file"] if self.shot_files else None}
        ok, note = (self.approver or (lambda c: (True, "Approved")))(card)
        card |= {"approved": ok, "note": note}
        self.approvals.append(card)
        return {"approved": ok, "note": note, "next": "Press Submit request on this screen." if ok else "Do not submit. Finish with what staff should do."}


def pdf_bytes(case_id: str, pages: list[dict]) -> bytes:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setSubject(json.dumps({"case": case_id, "pages": [p["page"] for p in pages]}))
    for p in pages:
        y = 750
        c.setFont("Courier", 9)
        for line in p["text"].splitlines():
            while line:
                c.drawString(40, y, line[:100])
                line = line[100:]
                y -= 12
        c.showPage()
    c.save()
    return buf.getvalue()
