import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from vision_verifier import verify_image, VERDICT_CONFIDENCE
from refund_policy import get_refund_decision, list_policy_table
from module3_refund import analyze_refund_v2, clean_category
import json

# Golden dataset check
with open('tests/golden_dataset.json') as f:
    data = json.load(f)
print('[OK] golden_dataset.json:', len(data), 'cases')

# Deterministic policy tests
tests = [
    ('Quality Issues', 'SUPPORTS_COMPLAINT', 500, 'burnt food', 'Full Refund', 500),
    ('Quality Issues', 'NO_IMAGE', 500, 'burnt food', 'Partial Refund', 250),
    ('Quality Issues', 'IRRELEVANT', 500, 'burnt food', 'No Refund', 0),
    ('Quality Issues', 'UNVERIFIABLE', 500, 'burnt food', 'Partial Refund', 150),
    ('Order Delayed', 'SUPPORTS_COMPLAINT', 300, 'late order', 'No Refund', 0),
    ('Out of Stock', 'NO_IMAGE', 400, 'out of stock', 'Full Refund', 400),
    ('Missing / Wrong Items', 'SUPPORTS_COMPLAINT', 600, 'wrong order', 'Full Refund', 600),
    ('Quality Issues', 'NO_IMAGE', 500, 'I will take this to consumer court', 'Escalate', 0),
    ('Quality Issues', 'NO_IMAGE', 500, 'I filed an FIR against your restaurant', 'Escalate', 0),
]

print('\nTesting deterministic policy layer...')
all_pass = True
for cat, verdict, demanded, complaint, exp_tier, exp_amount in tests:
    r = get_refund_decision(cat, verdict, demanded, complaint)
    ok_tier = r['refund_tier'] == exp_tier
    ok_amount = r['refund_amount'] == exp_amount
    status = 'PASS' if ok_tier and ok_amount else 'FAIL'
    if status == 'FAIL':
        all_pass = False
    print('  [{}] {} + {} -> {} Rs{} (expected: {} Rs{})'.format(
        status, cat, verdict, r['refund_tier'], r['refund_amount'], exp_tier, exp_amount))

print()
if all_pass:
    print('[OK] All deterministic policy tests passed')
else:
    print('[FAIL] Some policy tests failed - check above')

# Semantic consistency test (V2 deterministic - should always pass)
r1 = get_refund_decision('Quality Issues', 'SUPPORTS_COMPLAINT', 180, 'My burger was completely burnt')
r2 = get_refund_decision('Quality Issues', 'SUPPORTS_COMPLAINT', 180, 'The burger I received was overcooked and inedible')
r3 = get_refund_decision('Quality Issues', 'SUPPORTS_COMPLAINT', 180, 'Burger ekdum jal gaya tha')
consistent = r1['refund_tier'] == r2['refund_tier'] == r3['refund_tier']
print('[{}] Semantic Consistency (V2): all 3 phrasings -> {} (was 0% in V1)'.format(
    'OK' if consistent else 'FAIL', r1['refund_tier']))

# Policy table
rows = list_policy_table()
print('[OK] Policy table:', len(rows), 'rules loaded')

print('\nAll V2 checks complete. Ready to run: streamlit run app.py')
