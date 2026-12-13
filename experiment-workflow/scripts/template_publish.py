"""Publish a prepared method and its blank record layout as one project action."""
import argparse
import json
import sys
from pathlib import Path

import _common as C
import preparation
import record_format as R
import stage_templates as T
import template_review
import workflow as W


def validate_content(prepared, *, require_catalog):
    if not isinstance(prepared, dict):
        raise C.SkillError('待发布模板须为 JSON 对象')
    name = prepared.get('name')
    method = prepared.get('method')
    layout = prepared.get('layout')
    fmt = prepared.get('format', 'plain')
    if not all(isinstance(v, str) and v.strip() for v in (name, method, layout)):
        raise C.SkillError('方法名称、方法内容及空白记录均须提供')
    if fmt not in ('plain', 'staged'):
        raise C.SkillError('未知模板格式')
    staged = T.parse_content(method) if fmt == 'staged' else None
    preparation.catalog(method, required=require_catalog)
    R.render('20260101-000000', template={'record_layout': layout})
    return staged


def publish(root, prepared, *, require_catalog=False, require_review=False):
    staged = validate_content(prepared, require_catalog=require_catalog)
    if require_review or 'review' in prepared:
        template_review.require_confirmation(Path(root).resolve(), prepared, staged)
    return register(root, prepared, 'pair')


def register(root, prepared, kind):
    import template_center as M
    name = prepared['name']
    fmt = prepared.get('format', 'plain')
    p = C.Project(root)
    receipt = C.sha256_text(json.dumps([kind, prepared], sort_keys=True))
    with C.FileLock(p.state / 'workflow.lock'):
        W.recover_actions(p)
        p = C.Project(root)
        db = M.index(p)
        if receipt in db['receipts']:
            return dict(db['receipts'][receipt], reused=True)
        if p.cfg.get('method_templates') is None:
            p.cfg['method_templates'] = []
        entries = p.cfg['method_templates']
        matches = [e for e in entries if e['name'] == name]
        if len(matches) > 1:
            raise C.SkillError('存在重名方法，无法确定更新对象')
        old = matches[0] if matches and kind != 'layout' else None
        loaded = T.select(p, name) if old else None
        current = M.lookup(db['methods'], M.identity(loaded)) if old else None
        changed = kind != 'layout' and (not old or loaded['content'] != prepared['method']
                  or current.get('source','') != prepared.get('source','')
                  or loaded['format'] != fmt or (kind == 'pair' and not old.get('record_layout')
                  and 'method_hash' not in old))
        if old and str(prepared.get('expected_version')) != loaded['version'] and (
                changed or kind == 'pair' and loaded.get('record_layout') != prepared['layout']):
            raise C.SkillError('模板版本已变化，请重新比较并选择字段')
        if old and 'expected_revision' in prepared and prepared['expected_revision'] != current.get('revision', 0):
            raise C.SkillError('默认配对已变化，请重新比较')
        writes = {}
        record = None
        layout_changed = False
        if kind != 'method':
            layout = prepared['layout']
            previous = current and current['default']
            title = prepared.get('layout_name') or (previous or {}).get('name', name)
            versions = [x for x in db['records'] if x['name'] == title]
            last = versions[0] if versions else None
            base = M.lookup(db['records'], previous) if previous and previous['name'] == title else last
            if base and M.read_record(p, db, M.identity(base)) == layout and (
                    kind == 'pair' or base.get('source','') == prepared.get('source','')):
                record = base
            else:
                expected = prepared.get('expected_layout_version')
                if last and (kind == 'layout' or expected is not None or not previous or base != last):
                    if str(expected) != last['version']:
                        raise C.SkillError('记录模板版本已变化，请重新比较')
                if last and expected is None and any(x['sha256'] == C.sha256_text(layout) for x in versions):
                    raise C.SkillError('旧表内容须重新比较并明确选择版本')
                number = str(max([int(x['version']) for x in versions if x['version'].isascii()
                                  and x['version'].isdigit()] or [0]) + 1)
                path = Path('templates') / 'records' / C.sha256_text(title) / number / 'record.md'
                record = dict(name=title, version=number, path=path.as_posix(), sha256=C.sha256_text(layout),
                              source=prepared.get('source', ''), imported=bool(prepared.get('imported')))
                db['records'].insert(0, record)
                writes[p.root / path] = layout
                layout_changed = True
        entry = old
        if changed:
            method = prepared['method']
            if old and C.marked_blocks(loaded['content'], preparation.MARKER):
                preparation.catalog(method, required=True)
            base = Path('templates') / C.sha256_text(name)
            if not old:
                version = '1'
            elif not old.get('record_layout') and 'method_hash' not in old:
                version = 'generated-1'
                legacy = base / 'legacy' / C.sha256_text(loaded['version'])
                archived = dict(old, path=(legacy / 'method.md').as_posix(), version=loaded['version'])
                writes[p.root / archived['path']] = loaded['content']
                writes[p.root / legacy / 'pair.json'] = C.json_text(archived)
            else:
                prefix = 'generated-' if loaded['version'].startswith('generated-') else ''
                version = prefix + str(int(loaded['version'][len(prefix):]) + 1)
            folder = base / version
            entry = dict(old or {}, name=name, version=version, format=fmt,
                         path=(folder / 'method.md').as_posix(), method_hash=C.sha256_text(method))
            for key in ('record_layout', 'record_layout_sha256'):
                entry.pop(key, None)
            if record:
                entry.update(record_layout=record['path'], record_layout_sha256=record['sha256'])
            if old:
                entries[entries.index(old)] = entry
            else:
                entries.append(entry)
            current = dict(name=name, version=version, default=None, source=prepared.get('source', ''),
                           imported=bool(prepared.get('imported')))
            db['methods'].insert(0, current)
            writes[p.root / entry['path']] = method
            writes[p.root / folder / 'pair.json'] = C.json_text(entry)
        if kind == 'pair':
            M.link(db, current, M.identity(record))
        if any(path.exists() for path in writes):
            raise C.SkillError('目标版本文件已存在，拒绝覆盖')
        result = dict(version=entry['version'] if changed or not record else record['version'],
                      method_version=entry and entry['version'], layout_version=record and record['version'],
                      template=entry, reused=not (changed or layout_changed))
        db['receipts'][receipt] = result
        M.commit(p, db, writes)
        return result


def save_draft(root, prepared, *, require_review=False):
    if not isinstance(prepared, dict) or not preparation.text(prepared.get('name')):
        raise C.SkillError('模板草稿须提供方法名称')
    if not preparation.text(prepared.get('method')):
        raise C.SkillError('模板草稿须提供当前方法内容')
    try:
        if require_review or 'review' in prepared:
            staged = validate_content(prepared, require_catalog=True)
            template_review.require_confirmation(Path(root).resolve(), prepared, staged)
        else:
            preparation.catalog(prepared['method'], required=True)
        pending = None
    except C.SkillError as exc:
        pending = str(exc)
    payload = C.json_text({key: value for key, value in prepared.items() if key != 'review'})
    path = C.Project(root).state / 'template-drafts' / (C.sha256_text(payload) + '.json')
    if not path.exists():
        C.atomic_write_text(path, payload)
    return {'status': 'draft', 'path': str(path), 'publication_blocker': pending}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--input', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--preview-pair', action='store_true', help='查看默认配对变更、字段差异及确认令牌')
    mode.add_argument('--rebind', action='store_true', help='按预览令牌修改指定方法版本的默认表')
    mode.add_argument('--draft', action='store_true', help='保存待补草稿')
    mode.add_argument('--preview-review', action='store_true', help='预览本次候选的来源审阅项')
    args = parser.parse_args()
    try:
        prepared = json.loads(sys.stdin.buffer.read().decode('utf-8-sig')) if args.input == '-' else json.loads(Path(args.input).read_text(encoding='utf-8-sig'))
        root = C.find_project_root(args.project)
        if args.preview_pair or args.rebind:
            import template_center
            result = template_center.rebind(root, prepared, args.rebind)
        elif args.preview_review:
            staged = validate_content(prepared, require_catalog=True)
            result = template_review.preview(root, prepared, staged)
        elif args.draft:
            result = save_draft(root, prepared, require_review=True)
        else:
            result = publish(root, prepared, require_catalog=True, require_review=True)
        C.ok(result=result)
    except (C.SkillError, OSError, ValueError, TypeError, KeyError) as exc:
        C.die(str(exc), code='template_publish_error')


if __name__ == '__main__':
    main()
