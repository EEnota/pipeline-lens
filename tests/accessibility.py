"""Audit WCAG rules in a local test browser. Human usability is evaluated separately."""

from playwright.sync_api import sync_playwright
from pathlib import Path
import os, json

target = os.getenv("LENS_URL", "http://127.0.0.1:18187")
results = {}
with sync_playwright() as pw:
    b = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
    p = b.new_page(bypass_csp=True)
    p.goto(target)
    p.locator("h1").wait_for()
    p.add_script_tag(path="node_modules/axe-core/axe.min.js")

    def audit(name):
        p.evaluate("document.fonts.ready")
        results[name] = p.evaluate(
            """async()=>{let x=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {version:x.testEngine.version,passed:x.passes.length,manual:x.incomplete.map(y=>y.id),violations:x.violations.map(y=>({rule:y.id,targets:y.nodes.map(n=>n.target),reason:y.nodes[0].failureSummary}))}}"""
        )

    audit("desktop")
    for text in ["Новая проверка", "История", "Справка", "Экспорт"]:
        p.get_by_text(text, exact=True).first.click()
        p.locator("dialog").wait_for()
        audit(text)
        p.keyboard.press("Escape")
    p.get_by_text("Статистика сервера", exact=True).click()
    p.get_by_text("Сохранить JSON", exact=True).wait_for()
    audit("metrics")
    p.keyboard.press("Escape")
    p.set_viewport_size(dict(width=390, height=844))
    audit("mobile")
    b.close()
Path(os.getenv("AXE_REPORT", "evidence/accessibility.json")).write_text(
    json.dumps(results, indent=2, ensure_ascii=False)
)
for k, v in results.items():
    print(k, v["passed"], [y["rule"] for y in v["violations"]])
assert not any(v["violations"] for v in results.values())
