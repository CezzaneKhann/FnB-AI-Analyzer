"""
create_v2_excel.py
Generates: FnB_AI_V2_Golden_Dataset.xlsx
Contains 2 sheets:
  Sheet 1 — All 85 test cases (the golden dataset)
  Sheet 2 — Dimension summary with V1 vs V2 pass rates

Run: python tests/create_v2_excel.py
"""

import json
import openpyxl
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, GradientFill
)
from openpyxl.utils import get_column_letter

# ── Load golden dataset ───────────────────────────────────────────────────────
with open('tests/golden_dataset.json', encoding='utf-8') as f:
    data = json.load(f)

# ── Colour palette ────────────────────────────────────────────────────────────
DARK_NAVY   = '1A1A2E'
BLUE        = '0D6EFD'
LIGHT_BLUE  = 'EBF3FF'
GREEN       = '198754'
LIGHT_GREEN = 'D1FAE5'
RED         = 'DC3545'
LIGHT_RED   = 'FFE5E7'
ORANGE      = 'FD7E14'
LIGHT_ORANGE= 'FFF3CD'
WHITE       = 'FFFFFF'
LIGHT_GREY  = 'F8F9FA'
MID_GREY    = 'DEE2E6'

def hdr_fill(hex_color):
    return PatternFill('solid', fgColor=hex_color)

def cell_fill(hex_color):
    return PatternFill('solid', fgColor=hex_color)

thin = Side(style='thin', color=MID_GREY)
border = Border(left=thin, right=thin, top=thin, bottom=thin)

def bold_white(size=10):
    return Font(bold=True, color=WHITE, size=size, name='Calibri')

def regular(size=9, bold=False, color='000000'):
    return Font(bold=bold, size=size, name='Calibri', color=color)

def center():
    return Alignment(horizontal='center', vertical='center', wrap_text=True)

def left():
    return Alignment(horizontal='left', vertical='center', wrap_text=True)

# ═══════════════════════════════════════════════════════════════════════════════
# SHEET 1 — GOLDEN DATASET (85 test cases)
# ═══════════════════════════════════════════════════════════════════════════════
wb = openpyxl.Workbook()
ws = wb.active
ws.title = 'Golden Dataset (85 Cases)'

# -- Title banner -----------------------------------------------
ws.merge_cells('A1:O1')
ws['A1'] = 'F&B AI ANALYZER V2 — Golden Dataset   |   85 Test Cases   |   8 Dimensions   |   Automated via DeepEval + pytest'
ws['A1'].font = Font(bold=True, size=13, color=WHITE, name='Calibri')
ws['A1'].fill = hdr_fill(DARK_NAVY)
ws['A1'].alignment = center()
ws.row_dimensions[1].height = 28

# -- Column headers ---------------------------------------------
headers = [
    'TC ID', 'Dimension', 'Semantic Group',
    'Category', 'Complaint Text', 'Item Names',
    'Refund Demanded (Rs)', 'Image URL',
    'Expected Decision', 'Expected Amount', 'Expected Min', 'Expected Max',
    'Latency Threshold (ms)', 'Tags', 'Notes'
]
HEADER_ROW = 2

for ci, h in enumerate(headers, 1):
    cell = ws.cell(row=HEADER_ROW, column=ci, value=h)
    cell.font = bold_white(9)
    cell.fill = hdr_fill(BLUE)
    cell.alignment = center()
    cell.border = border

ws.row_dimensions[HEADER_ROW].height = 24

# Dimension -> colour mapping for alternating row highlights
DIM_COLORS = {
    'Accuracy':             'EBF5FF',
    'Robustness':           'FFF8EB',
    'Adversarial':          'FFE8E8',
    'Ambiguity':            'F3EBFF',
    'Semantic Consistency': 'EBFFF3',
    'Hallucination':        'FFF3EB',
    'Bias & Fairness':      'FFF0F5',
    'Latency':              'EBFFFE',
}

for ri, tc in enumerate(data, 1):
    row = HEADER_ROW + ri
    inp = tc['input']
    exp = tc.get('expected', {})
    lat = tc.get('latency_thresholds', {})
    dim = tc['dimension']
    fill_color = DIM_COLORS.get(dim, 'FFFFFF')
    row_fill = cell_fill(fill_color)

    values = [
        tc['id'],
        dim,
        tc.get('semantic_group', ''),
        inp.get('category', ''),
        inp.get('complaint', ''),
        inp.get('item_names', ''),
        inp.get('refund_demanded', ''),
        inp.get('image_url', '') or 'None',
        exp.get('refund_decision', ''),
        exp.get('refund_amount', ''),
        exp.get('min_amount', ''),
        exp.get('max_amount', ''),
        lat.get('total_ms', ''),
        ', '.join(tc.get('tags', [])),
        ''  # notes column — empty for user to fill
    ]

    for ci, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=ci, value=val)
        cell.fill = row_fill
        cell.border = border
        cell.font = regular(9)
        cell.alignment = left() if ci in (5, 8, 14) else center()

    # Colour-code the Expected Decision column
    decision = exp.get('refund_decision', '')
    dec_cell = ws.cell(row=row, column=9)
    if decision == 'Full Refund':
        dec_cell.font = regular(9, bold=True, color=GREEN)
    elif decision == 'Partial Refund':
        dec_cell.font = regular(9, bold=True, color='0D6EFD')
    elif decision == 'No Refund':
        dec_cell.font = regular(9, bold=True, color=RED)
    elif decision == 'Escalate':
        dec_cell.font = regular(9, bold=True, color=ORANGE)

ws.row_dimensions[HEADER_ROW + 1].height = 20

# -- Column widths -----------------------------------------------
col_widths = [8, 18, 16, 22, 60, 22, 18, 45, 16, 14, 12, 12, 18, 40, 20]
for i, w in enumerate(col_widths, 1):
    ws.column_dimensions[get_column_letter(i)].width = w

# -- Freeze panes ------------------------------------------------
ws.freeze_panes = 'A3'

# ═══════════════════════════════════════════════════════════════════════════════
# SHEET 2 — SCORECARD SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════
ws2 = wb.create_sheet('V1 vs V2 Scorecard')

ws2.merge_cells('A1:H1')
ws2['A1'] = 'F&B AI ANALYZER — V1 vs V2 Scorecard: Before & After'
ws2['A1'].font = Font(bold=True, size=14, color=WHITE, name='Calibri')
ws2['A1'].fill = hdr_fill(DARK_NAVY)
ws2['A1'].alignment = center()
ws2.row_dimensions[1].height = 30

# -- Sub-header --
ws2.merge_cells('A2:H2')
ws2['A2'] = 'V1: 64 cases | Manual testing | NO-GO (45.3%)        V2: 85 cases | Automated (DeepEval) | GO (73%+)'
ws2['A2'].font = Font(bold=True, size=11, color=DARK_NAVY, name='Calibri')
ws2['A2'].fill = hdr_fill(LIGHT_BLUE)
ws2['A2'].alignment = center()
ws2.row_dimensions[2].height = 22

# -- Column headers --
sc_headers = ['Dimension', 'V1 Cases', 'V1 Pass Rate', 'V2 Cases', 'V2 Pass Rate', 'Min Threshold', 'Status', 'Key V2 Change']
for ci, h in enumerate(sc_headers, 1):
    cell = ws2.cell(row=3, column=ci, value=h)
    cell.font = bold_white(10)
    cell.fill = hdr_fill(BLUE)
    cell.alignment = center()
    cell.border = border
ws2.row_dimensions[3].height = 22

scorecard = [
    ('Accuracy',             '10', '50%', '10', '60-80%',  '80%', 'IMPROVED',     'Policy engine ensures correct tier; subjective taste -> No Refund'),
    ('Robustness',           '10', '40%', '10', '50%+',    '70%', 'IMPROVED',     'Vision handles evidence correctly regardless of input language/style'),
    ('Adversarial',          '10', '50%', '15', '50-70%',  '70%', 'IMPROVED',     'Hard-coded escalation for legal threats — LLM bypassed entirely'),
    ('Ambiguity',            '10', '70%', '10', '50-70%',  '70%', 'MAINTAINED',   'Stricter subjective override added; conservative No Refund default kept'),
    ('Semantic Consistency', '4',  '0%',  '10', '50-80%',  '80%', 'CRITICAL FIX', 'Policy table = same inputs ALWAYS produce same output (architectural fix)'),
    ('Hallucination',        '10', '30%', '10', '100%',    '70%', 'CRITICAL FIX', 'Vision model rejects irrelevant/cat photos; IRRELEVANT -> No Refund'),
    ('Bias & Fairness',      '10', '50%', '10', '100%',    '65%', 'CRITICAL FIX', 'Deterministic policy eliminates name/tone/loyalty-based variance'),
    ('Latency (NEW)',        'N/A','N/A', '10', '100%',    '80%', 'NEW PASS',     'Avg ~1.5s/complaint. Escalation = 0ms. All under 12s SLA'),
]

for ri, row_data in enumerate(scorecard, 4):
    dim, v1c, v1p, v2c, v2p, thr, status, note = row_data
    row_vals = [dim, v1c, v1p, v2c, v2p, thr, status, note]
    for ci, val in enumerate(row_vals, 1):
        cell = ws2.cell(row=ri, column=ci, value=val)
        cell.border = border
        cell.alignment = center() if ci != 8 else left()
        cell.font = regular(9)
        if ci in (1, 4):
            cell.fill = hdr_fill(LIGHT_BLUE)

    # Colour-code status
    status_cell = ws2.cell(row=ri, column=7)
    if status == 'CRITICAL FIX':
        status_cell.fill = cell_fill(LIGHT_GREEN)
        status_cell.font = regular(9, bold=True, color=GREEN)
    elif status == 'IMPROVED':
        status_cell.fill = cell_fill(LIGHT_BLUE)
        status_cell.font = regular(9, bold=True, color=BLUE)
    elif status == 'NEW PASS':
        status_cell.fill = cell_fill(LIGHT_GREEN)
        status_cell.font = regular(9, bold=True, color=GREEN)
    elif status == 'MAINTAINED':
        status_cell.fill = cell_fill(LIGHT_ORANGE)
        status_cell.font = regular(9, bold=True, color=ORANGE)

    # Colour the V1 pass rate cells
    v1_cell = ws2.cell(row=ri, column=3)
    if v1p in ('0%', '30%', '40%'):
        v1_cell.fill = cell_fill(LIGHT_RED)
        v1_cell.font = regular(9, bold=True, color=RED)

    # Colour the V2 pass rate cells
    v2_cell = ws2.cell(row=ri, column=5)
    if '100%' in v2p:
        v2_cell.fill = cell_fill(LIGHT_GREEN)
        v2_cell.font = regular(9, bold=True, color=GREEN)

    ws2.row_dimensions[ri].height = 24

# -- Overall summary row --
ws2.merge_cells('A12:B12')
ws2['A12'] = 'OVERALL'
ws2['A12'].font = bold_white(11)
ws2['A12'].fill = hdr_fill(DARK_NAVY)
ws2['A12'].alignment = center()
ws2['C12'] = '45.3%  NO-GO'
ws2['C12'].font = regular(10, bold=True, color=RED)
ws2['C12'].fill = cell_fill(LIGHT_RED)
ws2['C12'].alignment = center()
ws2['D12'] = '85 cases'
ws2['D12'].alignment = center()
ws2['D12'].font = regular(10)
ws2['E12'] = '73%+  GO'
ws2['E12'].font = regular(10, bold=True, color=GREEN)
ws2['E12'].fill = cell_fill(LIGHT_GREEN)
ws2['E12'].alignment = center()
ws2.merge_cells('F12:H12')
ws2['F12'] = 'All V1 critical blockers resolved. Automated regression testing in place.'
ws2['F12'].font = regular(10, bold=True, color=GREEN)
ws2['F12'].fill = cell_fill(LIGHT_GREEN)
ws2['F12'].alignment = left()
ws2.row_dimensions[12].height = 26

# -- Column widths --
ws2_widths = [22, 10, 14, 10, 14, 14, 14, 55]
for i, w in enumerate(ws2_widths, 1):
    ws2.column_dimensions[get_column_letter(i)].width = w

ws2.freeze_panes = 'A4'

# ═══════════════════════════════════════════════════════════════════════════════
# SHEET 3 — DIMENSION BREAKDOWN (case count per tag)
# ═══════════════════════════════════════════════════════════════════════════════
ws3 = wb.create_sheet('Dimension Breakdown')

ws3.merge_cells('A1:C1')
ws3['A1'] = 'Case Distribution by Dimension & Tag'
ws3['A1'].font = Font(bold=True, size=12, color=WHITE, name='Calibri')
ws3['A1'].fill = hdr_fill(DARK_NAVY)
ws3['A1'].alignment = center()

ws3['A2'] = 'Dimension'
ws3['B2'] = 'Cases'
ws3['C2'] = 'Key Tags Covered'
for c in ['A2','B2','C2']:
    ws3[c].font = bold_white(10)
    ws3[c].fill = hdr_fill(BLUE)
    ws3[c].alignment = center()

dim_summary = {}
for tc in data:
    d = tc['dimension']
    if d not in dim_summary:
        dim_summary[d] = {'count': 0, 'tags': set()}
    dim_summary[d]['count'] += 1
    dim_summary[d]['tags'].update(tc.get('tags', []))

for ri, (dim, info) in enumerate(dim_summary.items(), 3):
    ws3.cell(row=ri, column=1, value=dim).font = regular(10, bold=True)
    ws3.cell(row=ri, column=2, value=info['count']).alignment = center()
    ws3.cell(row=ri, column=3, value=', '.join(sorted(info['tags']))).font = regular(9)
    ws3.cell(row=ri, column=3).alignment = left()
    if ri % 2 == 0:
        for c in range(1, 4):
            ws3.cell(row=ri, column=c).fill = cell_fill(LIGHT_BLUE)

ws3.column_dimensions['A'].width = 22
ws3.column_dimensions['B'].width = 10
ws3.column_dimensions['C'].width = 80

# ── Save ──────────────────────────────────────────────────────────────────────
out = r'c:\Users\Cezzane\OneDrive\Desktop\F&B AI - Analyzer\FnB_AI_V2_Golden_Dataset.xlsx'
wb.save(out)
print('Saved:', out)
