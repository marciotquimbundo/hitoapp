import json,sys
d=json.load(open(sys.argv[1])); out=[]
def w(o):
    if isinstance(o,dict):
        if "musicResponsiveListItemRenderer" in o: out.append(o["musicResponsiveListItemRenderer"])
        for v in o.values(): w(v)
    elif isinstance(o,list):
        for v in o: w(v)
w(d); print(sys.argv[1],len(out),"rows")
for r in out[:int(sys.argv[2])]:
    print(r.get("playlistItemData",{}).get("videoId"), [[ (x["text"], x.get("navigationEndpoint",{}).get("browseEndpoint",{}).get("browseEndpointContextSupportedConfigs",{}).get("browseEndpointContextMusicConfig",{}).get("pageType","-").replace("MUSIC_PAGE_TYPE_","")) for x in c["musicResponsiveListItemFlexColumnRenderer"]["text"].get("runs",[])] for c in r["flexColumns"]])
def paths(o,p=""):
    if isinstance(o,dict):
        if "musicShelfRenderer" in o: print("shelf at",p, [k for k in o["musicShelfRenderer"]])
        for k,v in o.items(): paths(v,p+"."+k)
    elif isinstance(o,list):
        for i,v in enumerate(o): paths(v,p+f"[{i}]")
paths(d)
