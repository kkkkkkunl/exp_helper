"""Windows 实验工作台。保持原工作流和只读检查不加载 GUI。"""
import argparse
import _common as C


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('projects', nargs='*', help='项目根目录或 experiment-project.yaml')
    parser.add_argument('--inspect', action='store_true', help='仅检查项目，不打开窗口')
    parser.add_argument('--tools',help='打开高级工具')
    parser.add_argument('--browser',action='store_true')
    args = parser.parse_args()
    if args.inspect:
        from desk_workspace import inspect
        C.emit([inspect(C.Project(C.find_project_root(item))) for item in args.projects])
        return
    if args.tools:
        from desk_ui import Window, NAV
        window = Window(args.projects)
        if args.tools=='助手':
            window.assistant(True)
        elif args.tools in NAV:
            window.navigate(args.tools)
        window.mainloop()
        return
    from workbench import Desk, serve
    desk = Desk(desktop=not args.browser)
    for root in args.projects:
        desk.register(root)
    import desk_connector
    desk_connector.prepare(desk)
    desk.snapshot(True,summary_only=True)
    serve(desk)


if __name__ == '__main__':
    main()
