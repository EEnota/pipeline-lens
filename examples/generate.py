import csv
from pathlib import Path

for step, name in enumerate(["source", "staging", "mart"]):
    with (Path(__file__).parent / (name + ".csv")).open("w", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["order_id", "customer_id", "amount", "region"])
        for i in range(1001, 3501):
            if (step and i in [1081, 1117, 1269, 1530]) or (
                step == 2 and i in [2078, 2491]
            ):
                continue
            amount = f"{(i * 53) % 5000}.50"
            row = [i, "C-" + str((i - 725) % 751), amount, "Москва"]
            if step and i in [1042, 1092, 1186, 1302, 1516]:
                row[1] = ""
            if step == 2 and i in [3072, 3092, 3112]:
                row[2] = amount.replace(".", ",")
            if step == 2 and i in [2182, 3119]:
                row[2] = "0"
            if step and i == 1600:
                row[3] = "Казань"
            if step == 2 and i == 2250:
                row[2] = "N/A"
            w.writerow(row)
            if step == 2 and i in [2048, 2125, 2189, 2296]:
                w.writerow(row)
