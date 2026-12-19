from threading import Thread
from urllib.request import urlopen
import os, webbrowser, time, uvicorn

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    url = f"http://127.0.0.1:{port}"

    def launch():
        for _ in range(60):
            try:
                with urlopen(url + "/api/health", timeout=1) as r:
                    if r.status == 200:
                        webbrowser.open(url)
                        return
            except OSError:
                time.sleep(0.25)

    if not os.getenv("NO_BROWSER"):
        Thread(target=launch, daemon=True).start()
    uvicorn.run("lens.api:app", host="127.0.0.1", port=port)
