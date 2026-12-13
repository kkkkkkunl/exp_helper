"""Check source references and conversation confirmations for imported methods."""
import re

import _common as C


STEP_SECTION = '# 实验阶段与步骤'
STEP_HEADING = re.compile(r'### \[([A-Za-z0-9_-]+/[A-Za-z0-9_-]+)\] (\S.*)')
CITATION = re.compile(r'〔(导入|补充)｜([^｜〔〕]+)｜([^｜〔〕]+)〕')
FENCE = re.compile(r' {0,3}(`{3,}|~{3,})(.*)')
ISSUE_KINDS = {'missing_step', 'blocking', 'nonblocking'}


def method_lines(method):
    """Yield visible Markdown lines, excluding structured template fences."""
    fence = None
    for line in method.splitlines():
        match = FENCE.fullmatch(line)
        if fence:
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = None
        elif match:
            fence = match[1]
        else:
            yield line.strip()
    if fence:
        raise C.SkillError('方法模板含未关闭的代码块')


def method_evidence(method, staged):
    in_steps, has_section, step = False, False, None
    steps, supplements = {}, []
    for line in method_lines(method):
        if not line:
            continue
        citations = CITATION.findall(line)
        if '〔' in CITATION.sub('', line) or any(
            not source.strip() or not locator.strip() for _, source, locator in citations
        ):
            raise C.SkillError(f'出处缺少来源或定位，或格式无效：{line}')
        for kind, source, locator in citations:
            if kind == '补充':
                supplements.append({'id': f'supplement-{len(supplements) + 1}',
                                    'kind': 'supplement', 'location': locator,
                                    'source': source, 'description': CITATION.sub('', line).strip()})
        if line.startswith('# '):
            in_steps = line == STEP_SECTION
            if in_steps and has_section:
                raise C.SkillError('方法模板重复声明实验阶段与步骤')
            has_section = has_section or in_steps
            step = None
        elif in_steps and line.startswith('## '):
            step = None
        elif in_steps:
            match = STEP_HEADING.fullmatch(line)
            if match:
                step = match[1]
                if step in steps:
                    raise C.SkillError(f'重复的步骤编号：{step}')
                steps[step] = False
            elif step is None or not line.startswith('- '):
                raise C.SkillError(f'步骤须用带编号的标题和条目呈现：{line}')
            elif not citations or not CITATION.sub('', line)[2:].strip():
                raise C.SkillError(f'步骤 {step} 的条目缺少正文或可定位出处：{line}')
            else:
                steps[step] = True
    if not has_section:
        raise C.SkillError(f'方法模板缺少 {STEP_SECTION} 章节')
    empty = [name for name, has_evidence in steps.items() if not has_evidence]
    if empty:
        raise C.SkillError('步骤缺少有依据的内容：' + '、'.join(empty))
    if staged is not None:
        declared = {f"{stage['id']}/{item['id']}" for stage in staged['stages'] for item in stage['steps']}
        if steps.keys() != declared:
            mismatch = sorted(steps.keys() ^ declared)
            raise C.SkillError('阶段定义与正文的步骤不一致：' + '、'.join(mismatch))
    return steps, supplements


def preview(root, candidate, staged):
    review = candidate.get('review')
    if not isinstance(review, dict) or not isinstance(review.get('issues'), list):
        raise C.SkillError('导入模板须提供 review.issues 审阅清单')
    steps, supplements = method_evidence(candidate['method'], staged)
    issues, seen = [], {item['id'] for item in supplements}
    for item in review['issues']:
        keys = ('id', 'kind', 'location', 'description')
        if not isinstance(item, dict) or not all(
            isinstance(item.get(key), str) and item[key].strip() for key in keys
        ):
            raise C.SkillError('每项审阅缺项须提供 id、kind、location 和 description')
        issue = {key: item[key].strip() for key in keys}
        issue_id = C.safe_id(issue['id'])
        if issue['kind'] not in ISSUE_KINDS or issue_id in seen or issue_id.startswith('supplement-'):
            raise C.SkillError(f'审阅项编号重复、保留或类型无效：{issue_id}')
        seen.add(issue_id)
        issues.append(issue)
    if not steps and not any(item['kind'] == 'missing_step' for item in issues):
        raise C.SkillError('方法没有操作步骤，须列明步骤缺项并由用户确认')
    payload = {key: candidate.get(key) for key in ('name', 'method', 'layout', 'format', 'expected_version')}
    for key in ('kind', 'source', 'layout_name', 'expected_layout_version', 'expected_revision'):
        if key in candidate:
            payload[key] = candidate[key]
    payload.update(project=str(root), issues=issues)
    return {'candidate_hash': C.sha256_text(C.json_text(payload)),
            'confirmable': supplements + [item for item in issues if item['kind'] != 'blocking'],
            'blockers': [item for item in issues if item['kind'] == 'blocking']}


def require_confirmation(root, candidate, staged):
    report = preview(root, candidate, staged)
    if report['blockers']:
        descriptions = '、'.join(item['location'] + ' ' + item['description'] for item in report['blockers'])
        raise C.SkillError('仍有发布阻断项：' + descriptions)
    required = report['confirmable']
    if not required:
        return
    confirmation = candidate['review'].get('confirmation')
    if confirmation is None:
        pending = '、'.join(item['id'] + ' ' + item['location'] for item in required)
        raise C.SkillError('须取得用户明确确认后才能发布：' + pending)
    if not isinstance(confirmation, dict) or confirmation.get('candidate_hash') != report['candidate_hash']:
        raise C.SkillError('审阅确认与本次候选不一致，请重新预览并确认')
    accepted = confirmation.get('accepted')
    if not isinstance(accepted, list) or not all(isinstance(item, str) for item in accepted):
        raise C.SkillError('审阅确认须列出用户明确接受的项目编号')
    required_by_id = {item['id']: item for item in required}
    if set(accepted) - required_by_id.keys():
        raise C.SkillError('审阅确认含本次候选未列出的项目编号')
    pending = [item for item in required_by_id if item not in accepted]
    if pending:
        raise C.SkillError('仍有审阅项未获用户确认：' + '、'.join(pending))
