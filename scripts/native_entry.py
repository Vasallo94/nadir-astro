"""Console entry point shared by both standalone MCP packagers."""

if __name__ == "__main__":
    from multiprocessing import freeze_support

    freeze_support()
    from nadir.mcp.server import main

    main()
