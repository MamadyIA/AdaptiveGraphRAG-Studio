import re, unicodedata, hashlib, json
BUNDLE_SHA='fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a'
ARCHIVE_SHA='2def97ea59de266d75a38134a2b85dd8136826b5b10151915fc6640c1e025482'
PARQUET_SHA='ca591ad37d01eb0a0363f3274a13b816c9001c4f21d73d74418f8decb37fbd8d'
VERSION='graph-lab-v1.0'
VARIANTS={'G0':'Mentions seules','G1':'Graphe historique','G2':'Filtrage prudent','G3':'Unités textuelles','G4':'Affirmations sourcées'}
BITS={g:1<<i for i,g in enumerate(VARIANTS)}
ALL=31
RULES={
 'negation':r"\b(?:no|not|never|neither|nor|without|cannot|none|nothing|nobody)\b|n['’]t\b",
 'modalite':r'\b(?:may|might|could|would|should|can|possibly|possible|likely|unlikely|perhaps|probably|potentially|seem(?:s|ed)?|appear(?:s|ed)?)\b',
 'condition':r'\b(?:if|unless|provided that|in case|depending on|on condition that|as long as)\b',
 'discours':r'\b(?:believe[sd]?|think[s]?|thought|suspect[sd]?|suppose[sd]?|allege[sd]?|claim[sd]?|report(?:s|ed)?|say[s]?|said)\b'}
COMPILED={k:re.compile(v,re.I) for k,v in RULES.items()}
FAMILIES={'causal':['cause','lead','produce','trigger','result','reduce','increase','prevent'],'temporal':['precede','follow','begin','end','start','finish'],'social':['know','meet','marry','love','hate','help','visit','tell'],'medical':['treat','diagnose','detect','test','recommend','prescribe','affect'],'spatial':['locate','live','arrive','leave','enter','reach'],'possession':['have','own','possess','contain','include','hold']}
FAMILY={x:k for k,v in FAMILIES.items() for x in v}
STOP=frozenset('a an the and or but of in on at by for from to with as is are was were be been being it its this that these those he she they we you i me him her them us my your his their our which who whom whose what when where why how do does did have has had can could may might would should will shall not no so than then there here into about over under up down out all any some such other more most only also'.split())
def sha(b):return hashlib.sha256(b).hexdigest()
def fingerprint(x):return sha(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def terms(x):return set(re.findall(r'\w+',unicodedata.normalize('NFKC',x).casefold()))-STOP
def flags(text):return {k:sorted({m.group().casefold() for m in p.finditer(text)}) for k,p in COMPILED.items() if p.search(text)}
def family(predicate):return FAMILY.get(predicate.casefold().split()[0] if predicate.strip() else '', 'autre')
def units(text,protected):
    """Exact character spans; never split recorded evidence. Not a linguistic sentence parser."""
    intervals=sorted(protected);cuts=[0];i=0;right=0
    for m in re.finditer(r'[.!?]["”’\')\]]*\s+',text):
        cut=m.end()
        if re.search(r'\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc|e\.g|i\.e)\.["”’\')\]]*\s*$',text[max(0,cut-25):cut],re.I):continue
        while i<len(intervals) and intervals[i][0]<cut:
            right=max(right,intervals[i][1]);i+=1
        if right<=cut and cut<len(text):cuts.append(cut)
    cuts.append(len(text));return list(zip(cuts,cuts[1:]))
def protocol():
    return {'version':VERSION,'bundle_sha256':BUNDLE_SHA,'archive_sha256':ARCHIVE_SHA,'parquet_sha256':PARQUET_SHA,'variants':VARIANTS,'rule_patterns':RULES,'lexical_families':FAMILIES,'stop_words':sorted(STOP),'unit_method':'punctuation_segments_protected_spans_v1','scope':'document','weights':{'entity_to_chunk':1,'chunk_to_entity':'idf','syntax':.25,'unit_to_chunk':1,'chunk_to_unit':.5,'entity_to_unit':.5,'unit_to_entity':'.5*idf','entity_to_claim':.25,'claim_to_entity':.25,'claim_to_unit':.5,'unit_to_claim':.25,'document_containment':0},'retrieval':{'seed':'archived selected Vector context passages; original ranks; reciprocal rank; 100% passage seeds; no query entity seeds','top_k':10,'alpha':.85,'tolerance':1e-7,'max_iter':150,'budget':'top 10 passages only; no generation or token matching','scope':'80 previously used questions; exploratory, not a new held-out test','metric':'mean per-statement lexical term coverage of best of top 10 passages; custom stop words, not official Evidence Recall'},'audit':'300 earlier single-AI judgments; descriptive, not independent; used to motivate rules','limitations':['No semantic validation of candidate triples','No new LLM generation','No cross-document entity merges','No causal claim from marker detection','No new held-out test','No direct comparison with frozen D2 metrics','Document containment excluded from PPR/topology comparison','G4 adds assertion paths to G3; not a validation of new semantic relations']}
