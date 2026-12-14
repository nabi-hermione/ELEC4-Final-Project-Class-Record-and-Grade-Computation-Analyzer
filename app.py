import os

from server import app


if __name__ == "__main__":
    # Local runs listen on 127.0.0.1 only. Windows can block 0.0.0.0 and ports
    # 5000/8000 (reserved ports), so the default is 8080. Render uses gunicorn.
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 8080))
    print(f"Open http://{host}:{port}")
    app.run(host=host, port=port, debug=False)
