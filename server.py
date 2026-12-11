import os

from flask import Flask, render_template  # type: ignore[import-not-found]

app = Flask(
    __name__,
    template_folder=os.path.join("app", "templates"),
    static_folder=os.path.join("app", "static"),
)


def page(endpoint, template):
    app.add_url_rule(
        f"/{endpoint}" if endpoint != "dashboard" else "/",
        endpoint,
        lambda: render_template(template),
    )


page("dashboard", "dashboard.html")
page("grades", "grades.html")
page("class_record", "class_record.html")
page("upload", "upload.html")
page("criteria", "criteria.html")
page("statistics", "statistics.html")
page("pipeline", "pipeline.html")
page("architecture", "architecture.html")
page("ai_slop", "ai_slop.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)