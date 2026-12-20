"""Deploy the paired agent skills without initializing an experiment project."""
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

if __name__ == '__main__':
    # The pinned bootstrap can sit beside the three unmodified release folders.
    here = Path(__file__).resolve().parent
    workflow = here.parent if here.name == 'scripts' else here / 'experiment-workflow'
    sys.path.insert(0, str(workflow / 'scripts'))

import _common as C

PROJECT_DIRS = {'codex': '.agents', 'claude-code': '.claude', 'cursor': '.cursor'}


def _redirect(path):
    if not os.path.lexists(path):
        return False
    return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0)
                                     & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _contents(root):
    # Compare the full installed payload, excluding the same caches as copytree.
    import hashlib
    result = {}
    for folder, dirs, files in os.walk(root, onerror=_raise_error):
        dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__')]
        for name in dirs + files:
            path = Path(folder) / name
            if _redirect(path):
                raise C.SkillError('技能内存在重定向：' + str(path))
            if name in dirs:
                result[path.relative_to(root)] = None
            elif not name.endswith('.pyc'):
                if not path.is_file():
                    raise C.SkillError('技能文件异常：' + str(path))
                result[path.relative_to(root)] = hashlib.sha256(path.read_bytes()).digest()
    return result


def _raise_error(error):
    raise error


def deploy(project=None, user=False, source=None, *, reuse=False, agent='codex'):
    if (project is None) == (not user):
        raise C.SkillError('请选择明确项目或个人全局部署，二者不可同时使用')
    main = Path(source or Path(__file__).resolve().parent.parent).resolve()
    entry = main.parent / 'exp'
    origins = (entry, main, main.parent / 'expmodel')
    for folder, name in ((main, 'experiment-workflow'), (entry, 'exp'), (origins[2], 'expmodel')):
        manifest = folder / 'SKILL.md'
        if not manifest.is_file() or not os.access(manifest, os.R_OK):
            raise C.SkillError('安装源不完整：' + str(manifest))
        metadata, _ = C.split_frontmatter(manifest.read_text(encoding='utf-8'))
        if not metadata or metadata.get('name') != name or not metadata.get('description'):
            raise C.SkillError('技能名称或描述无效：' + str(manifest))
    for name in ('scripts', 'references', 'assets'):
        if not (main / name).is_dir():
            raise C.SkillError('主技能资源缺失：' + str(main / name))
    if agent not in PROJECT_DIRS or (user and (reuse or agent != 'codex')):
        raise C.SkillError('仅允许在指定项目内复用技能')
    base = Path.home() if user else Path(project).resolve()
    if reuse:
        home = Path.home().resolve()
        reserved = [home / d for d in (*PROJECT_DIRS.values(), '.codex')]
        if (not Path(project).is_absolute() or _redirect(Path(project))
                or base in (home, base.parent) or not base.is_dir()
                or any(base.is_relative_to(path) for path in reserved)):
            raise C.SkillError('请指定独立的项目根目录绝对路径')
    destination = base / PROJECT_DIRS[agent] / 'skills'
    # Reject recursion and symlink redirects before any writes.
    for parent in (base, destination.parent, destination):
        if _redirect(parent):
            raise C.SkillError('部署目录不能是符号链接：' + str(parent))
    for origin in origins:
        if destination.resolve().is_relative_to(origin):
            raise C.SkillError('目标位于技能源内，拒绝递归安装')
    targets = [destination / origin.name for origin in origins]
    def check_targets():
        for target in targets:
            if os.path.lexists(target):
                raise C.SkillError('技能目标已存在，拒绝覆盖：' + str(target))
    if not reuse:
        check_targets()
    destination.mkdir(parents=True, exist_ok=True)
    lock = destination / '.experiment-workflow-install.lock'
    if _redirect(lock):
        raise C.SkillError('技能锁文件不能重定向')
    with C.FileLock(lock):
        if reuse and any(os.path.lexists(path) for path in targets):
            for origin, target in zip(origins, targets):
                if (_redirect(target) or not target.is_dir()
                        or _contents(origin) != _contents(target)):
                    raise C.SkillError('项目技能缺失或与安装源不同，已保留原件：' + str(target))
            return {'scope': 'project', 'skills': [str(p) for p in targets],
                    'reused': True, 'selector_verified': False}
        check_targets()
        # Copy completely before publishing either skill. Keep recovery evidence
        # on a publication failure rather than deleting uncertain destinations.
        with tempfile.TemporaryDirectory(prefix='.exp-install-', dir=str(destination)) as stage:
            stage = Path(stage)
            for origin in origins:
                shutil.copytree(origin, stage / origin.name,
                                ignore=shutil.ignore_patterns('__pycache__', '.git', '*.pyc'))
            published = []
            try:
                for target in targets:
                    for attempt in range(5):
                        try:
                            (stage / target.name).rename(target)
                            break
                        except PermissionError:
                            if attempt==4 or target.exists():
                                raise
                            import time
                            time.sleep(0.1*(attempt+1))
                    published.append(str(target))
                if reuse:
                    for origin, target in zip(origins, targets):
                        if _redirect(target) or _contents(origin) != _contents(target):
                            raise C.SkillError('部署后技能核验失败：' + str(target))
            except OSError as exc:
                raise C.SkillError('共同部署中断；已发布=' + repr(published)
                                   + '；请核对目标后恢复，未完成部分需重新部署：' + str(exc)) from exc
    return {'scope': 'user' if user else 'project',
            'skills': [str(p) for p in targets], 'selector_verified': False,
            'next_action': ('在目标项目输入 $exp 并选择入口；未出现时重新发现或重启 Codex。'
                            if agent == 'codex' else '在对应 Agent 中重新打开项目并核对 exp 入口。')}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--agent', choices=PROJECT_DIRS, required=True)
    args = parser.parse_args()
    try:
        receipt = deploy(project=args.project, source=workflow, reuse=True, agent=args.agent)
        receipt.update(agent=args.agent, project=str(Path(args.project).resolve()))
        receipt.setdefault('reused', False)
        C.ok(**receipt)
    except (C.SkillError, OSError, ValueError) as error:
        C.die(str(error), code='install_error')
