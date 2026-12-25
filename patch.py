import sys
p = sys.argv[1] + "/apps/ios/Hito/HitoApp.swift"
t = open(p).read(); old = ".task { await model.open() }"
assert t.count(old) == 1
open(p, "w").write(t.replace(old, ".task { if LabHarness.scenario != nil { await LabHarness.run() } else { await model.open() } }"))
