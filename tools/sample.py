"""Emit 100 synthetic rows, with ten duplicate ids."""

import csv
import sys

out = csv.writer(sys.stdout)
out.writerow(["demo_serial"])
out.writerows([[i] for i in [*range(101, 191), *range(101, 111)]])
