"""Generate fictional transactions locally; output is ignored by Git."""
import csv
import os
from datetime import date, timedelta
from pathlib import Path

PRIORITY_CODE = os.getenv('PRIORITY_CODE', '91')

ROOT = Path(__file__).resolve().parents[1]


def generate(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = ['Order ID', 'Reference Retrieval Number (RRN)',
               'Transaction Amount (amount only)', 'Transaction Date',
               'Transaction Type', 'Transaction Gateway Response Code', 'Acquirer Response Code']
    with path.open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(headers)
        for index in range(1, 21):
            writer.writerow([f'DEMO-ORDER-{index:04}', f'DEMO-RRN-{index:04}',
                             f'{index * 5}.00', (date(2026, 11, 1) + timedelta(days=index % 7)).isoformat(),
                             'Purchase' if index % 5 == 0 else 'Refund',
                             'Approved' if index % 6 == 0 else 'Declined',
                             PRIORITY_CODE if index % 3 == 0 else '05'])
    return path


if __name__ == '__main__':
    path = generate(ROOT / 'samples/generated/demo_transactions.csv')
    print('Generated 20 fictional rows in:', path.relative_to(ROOT))
