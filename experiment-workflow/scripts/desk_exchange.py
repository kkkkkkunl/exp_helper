"""Offline, data-only XLSX and CSV interchange. No macro or formula evaluation."""
import csv
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import desk_stock as K
import _common as C

FIELDS = dict(id='容器编号',product='资料编号',batch='批次',name='名称',quantity='余量',unit='单位',
              location='位置',expiry='有效期',low_threshold='预警量',details='资料详情')
NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def xlsx(path,rows):
    with ZipFile(path,'x',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        for file,target,kind in [('_rels/.rels','xl/workbook.xml','officeDocument'),
                                 ('xl/_rels/workbook.xml.rels','worksheets/sheet1.xml','worksheet')]:
            z.writestr(file,f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/{kind}" Target="{target}"/></Relationships>')
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{NS}" xmlns:r="{REL}"><sheets><sheet name="明细" sheetId="1" r:id="rId1"/></sheets></workbook>')
        out = [f'<worksheet xmlns="{NS}"><sheetData>']
        for i,row in enumerate(rows,1):
            out.append(f'<row r="{i}">')
            for value in row:
                if type(value) in (float,int):
                    out.append(f'<c t="n"><v>{value}</v></c>')
                else:
                    s = escape(str(value) if value is not None else '')
                    out.append(f'<c t="inlineStr"><is><t xml:space="preserve">{s}</t></is></c>')
            out.append('</row>')
        z.writestr('xl/worksheets/sheet1.xml',''.join(out)+'</sheetData></worksheet>')


def read(path,preview=False):
    if Path(path).suffix.lower()=='.csv':
        with open(path,encoding='utf-8-sig',newline='') as f:
            return list(csv.reader(f))
    with ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>100_000_000:
            raise C.SkillError('表格过大，请拆分')
        strings = []
        if 'xl/sharedStrings.xml' in z.namelist():
            strings = [''.join(s.itertext()) for s in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        rows = []
        for row in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).findall('.//{*}row'):
            values = []
            for cell in row.findall('{*}c'):
                if cell.find('{*}f') is not None and not preview:
                    raise C.SkillError('存在公式，请先转换为值：'+cell.get('r',''))
                if cell.get('r'):
                    col = 0
                    for char in re.match('[A-Z]+',cell.get('r'))[0]:
                        col = 26*col+ord(char)-64
                    if col>16384:
                        raise C.SkillError('列号无效')
                    values.extend(['']*(col-len(values)-1))
                value = cell.findtext('{*}v','')
                if cell.get('t')=='s':
                    value = strings[int(value)]
                if cell.get('t')=='inlineStr':
                    value = ''.join(cell.itertext())
                values.append(value)
            rows.append(values)
            if preview and len(rows)>=500:
                break
        return rows


def export(path,objs):
    rows = [list(FIELDS.values())]
    for obj in objs:
        rows.append([json.dumps(obj.get(k,{}),ensure_ascii=False) if k=='details' else obj.get(k) for k in FIELDS])
    xlsx(path,rows)


def validate(p,kind,rows,mapping=None):
    if not rows:
        raise C.SkillError('空表')
    existing = K.containers(p)
    headers = rows[0]
    if len(set(headers))!=len(headers):
        raise C.SkillError('重复表头')
    mapping = {**FIELDS,**(mapping or {})}
    seen,lines,errors,duplicates = set(),[],[],[]
    for index,row in enumerate(rows[1:],2):
        if not any(row):
            continue
        raw = dict(zip(headers,row))
        values = {k:raw.get(v,'') for k,v in mapping.items()}
        try:
            sid = C.safe_id(values['id'])
            if sid in seen:
                raise ValueError('重复容器编号')
            seen.add(sid)
            if not all(values[k] for k in ('unit','batch','product')):
                raise ValueError('缺少单位、批次或资料编号')
            values.update(op='入库',kind=kind,quantity=K.amount(float(values['quantity'])) if values['quantity']!='' else None,
                          low_threshold=K.amount(float(values['low_threshold'] or 0)),details=json.loads(values['details'] or '{}'))
            K.alerts(values)
            if (kind,sid) in existing:
                old = existing[kind,sid]
                if any(values[k]!=(old.get(k) or '' if k in ('expiry','location','name') else old.get(k)) for k in FIELDS):
                    raise ValueError('已有编号的内容或单位不一致')
                duplicates.append(index)
            else:
                lines.append(values)
        except (ValueError,RuntimeError,TypeError) as exc:
            errors.append(f'第 {index} 行：{exc}')
    return lines,errors,duplicates
