import uvicorn


def main() -> None:
    uvicorn.run(
        "app.server:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=["app", "static"],
    )


if __name__ == "__main__":
    main()
