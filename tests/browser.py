import os, json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

url = os.getenv("LENS_URL", "http://127.0.0.1:18187")
out = Path(os.getenv("REPORT_DIR", "evidence/compose"))
out.mkdir(exist_ok=True, parents=True)
checks = []
with sync_playwright() as pw:
    b = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
    p = b.new_page(viewport={"width": 1360, "height": 1000}, device_scale_factor=1.5)
    p.set_default_timeout(6000)
    errors = []
    p.on("pageerror", lambda e: (print(str(e)), errors.append(str(e))))

    def click(t):
        p.get_by_text(t, exact=True).first.click()

    def shot(t):
        p.evaluate("document.fonts.ready")
        p.screenshot(path=out / (t + ".png"), full_page=True)

    print(p.request.get(url + "/api/health").text(), flush=True)
    p.goto(url)
    click("Справка")
    click("Открыть демо")
    expect(p.locator(".detail")).to_contain_text("1042")
    p.wait_for_timeout(300)
    shot("dashboard")
    checks.append("demo")
    p.locator(".stage").last.click()
    expect(p.locator(".journal")).not_to_contain_text("1042")
    click("Сбросить")
    search = p.get_by_placeholder("Ключ или поле")
    search.fill("2048")
    expect(p.locator(".detail")).to_contain_text("2 стр.")
    click("SQL для проверки повторов")
    checks.append("stage, search and SQL")
    if p.get_by_text("Спросить ИИ").count():
        with p.expect_response("**/advice", timeout=90000) as res:
            click("Спросить ИИ")
        (out / "live.json").write_text(
            json.dumps(res.value.json(), ensure_ascii=False, indent=2)
        )
        checks.append("model endpoint")
    shot("duplicate")
    click("Записать решение")
    p.get_by_label("Решение", exact=True).select_option("confirmed")
    p.get_by_label("Заметка").fill("Проверить JOIN")
    click("Сохранить")
    expect(p.locator(".detail")).to_contain_text("Заметка ·")
    p.reload()
    search.fill("2048")
    expect(p.locator(".detail")).to_contain_text("Проверить JOIN")
    checks.append("persist after reload")
    search.fill("3072")
    expect(p.locator(".detail")).to_contain_text("Формат числа")
    checks.append("format")
    click("Экспорт")
    with p.expect_download() as dl:
        click("Скачать CSV")
    assert "2048" in dl.value.path().read_text()
    p.keyboard.press("Escape")
    assert p.pdf(format="A4").startswith(b"%PDF")
    checks.append("CSV and print")
    click("Новая проверка")
    upload = p.locator("input[type=file]")
    upload.set_input_files(
        ["examples/source.csv", "examples/staging.csv", "examples/mart.csv"]
    )
    click("Проверить структуру")
    expect(p.locator("dialog select")).to_have_value("order_id")
    shot("upload")
    p.get_by_placeholder("Название проверки").fill("Тест загрузки")
    click("Сравнить снимки")
    expect(p.locator("h1")).to_have_text("Тест загрузки")
    checks.append("upload, profile and compare")
    click("Новая проверка")
    upload.set_input_files(
        [
            dict(name="ok.csv", mimeType="text/csv", buffer=b"id,x\n1,a"),
            dict(name="bad.csv", mimeType="text/csv", buffer=b'id,x\n1,"a'),
        ]
    )
    click("Проверить структуру")
    expect(p.get_by_role("alert")).to_contain_text("bad.csv")
    p.keyboard.press("Escape")
    expect(p.locator("h1")).to_have_text("Тест загрузки")
    checks.append("invalid input preserves report")
    click("История")
    p.locator("dialog .file button").nth(2).click()
    expect(p.locator("h1")).to_have_text("Заказы интернет-магазина")
    checks.append("history")
    for width in [390, 768, 1024, 1440]:
        p.set_viewport_size(dict(width=width, height=844))
        p.wait_for_timeout(300)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        if width == 390:
            shot("mobile")
    checks.append("four widths")
    click("Справка")
    click("Работа сервера и ИИ")
    with p.expect_download() as save:
        click("Сохранить JSON")
    assert json.loads(save.value.path().read_text())["http"]["2xx"] > 0
    p.keyboard.press("Escape")
    checks.append("telemetry export")
    click("Справка")
    click("Проверить удобство за 6 заданий")
    click("Начать задания")
    expect(p.locator(".pilot")).to_contain_text("Задание 1 из 6")
    for _ in range(6):
        click("Не получилось")
    p.get_by_label("Оценка удобства").select_option("3")
    with p.expect_download() as dl:
        click("Сохранить ответы на компьютер")
    assert len(json.loads(dl.value.path().read_text())["rows"]) == 6
    p.get_by_label("Завершить сеанс").click()
    checks.append("synthetic pilot UI only")
    assert not errors, errors
    print(checks)
    (out / "browser.json").write_text(
        json.dumps(dict(browser=b.version, checks=checks, errors=errors), indent=2)
    )
    b.close()
