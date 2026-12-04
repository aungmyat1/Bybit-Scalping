> **Archived copy.** The Checker passed the original file, SHA-256 `faa09bad770f295af1e02c17f38e60f8b5da8627c316367254e4d3193338421e`. In this copy, only the link targets were rewritten from absolute `D:/` paths to repo-relative ones.

# M-DATA-01A — revised report (Prompt C)

## Opening state

```
$ git --no-pager rev-parse HEAD; git --no-pager status --short
```

```
d227757d5a99bab67211b5ff471c239be7e48579
 M docs/03-methodology/PROFESSIONAL_SOP_MAPPING.md
 M docs/06-plans/cards/INTEGRATION_BATCHES.md
 M docs/evidence/CHECK_C-1.md
 M docs/evidence/REWORK3_GRID_PARITY.md
?? docs/06-plans/cards/M-DATA-01A_PROMPT.md
?? docs/06-plans/cards/M-DATA-01_PROMPT.md
?? docs/evidence/CHECK_M-DATA-01.md
```

Closing state (C29) is byte-identical. Nothing created, edited, staged or committed **inside the repository**. No network call. No script under `scripts/` executed. Commands marked **reads real data (read-only)** touch files under `data/` or `docs/evidence/`.

**No command in this revision writes any file, anywhere, temp included.** Earlier revisions of this report ran an attributes probe that created `%TEMP%\gitattrs_probe\attributes`, `%TEMP%\gitattrs_probe2\attributes` and `%TEMP%\gitattrs_probe3\attributes`. All three were created **outside** the repository, none was ever staged, and **all three have since been deleted**. The attribute evidence now rests on C10 alone, which compares hashes in memory.

---

## 1. Compatibility (A-01, A-03 — unchanged)

`verify_manifest()` reads one key: [bars.py:174](../../src/bybit_ai_exec/bars.py#L174) `expected = manifest.get("csv_sha256")`; function at [bars.py:154–179](../../src/bybit_ai_exec/bars.py#L154).

| Reader | path:line | Keys read |
|---|---|---|
| `verify_manifest` | [bars.py:154](../../src/bybit_ai_exec/bars.py#L154), key [:174](../../src/bybit_ai_exec/bars.py#L174) | `csv_sha256` |
| `operate` | [operate.py:38](../../src/bybit_ai_exec/operate.py#L38), [:440–441](../../src/bybit_ai_exec/operate.py#L440), [:444](../../src/bybit_ai_exec/operate.py#L444) | delegates |
| `three_methods_v0.binance_section` | [three_methods_v0.py:431](../../scripts/three_methods_v0.py#L431), [:441–445](../../scripts/three_methods_v0.py#L441) | `months_used`, `first_bar_utc`, `last_bar_utc`, `m5_bars`, `m5_gap_events`, `incomplete_m5_buckets_dropped` |
| `fetch_bars` echo | [fetch_bars.py:188–190](../../scripts/fetch_bars.py#L188) | `rows`, `csv_sha256`, `first_bar_utc`, `last_bar_utc` |
| `refresh_bars` echo | [refresh_bars.py:253–255](../../scripts/refresh_bars.py#L253) | `rows`, `csv_sha256`, `first_bar_utc`, `last_bar_utc` |
| `fetch_funding` echo | [fetch_funding.py:130–132](../../scripts/fetch_funding.py#L130) | `rows`, `csv_sha256`, `first_funding_utc`, `last_funding_utc` |
| `build_m5_from_binance` echo | [build_m5_from_binance.py:170–175](../../scripts/build_m5_from_binance.py#L170) | `timestamp_units`, `first_bar_utc`, `last_bar_utc` |

**Migration rule — additive only.** `csv_sha256` stays top-level; nothing renamed, nested or removed; new keys flat. [CHECK_M-DATA-01.md:133](../../docs/evidence/CHECK_M-DATA-01.md#L133) records that a nested `csv.sha256` breaks `verify_manifest`. Existing files keep their bytes.

---

## 2. Schema (A-04 — revised)

| # | Field | Type | Req | Validation | Failure | Consumer |
|---|---|---|---|---|---|---|
| 1 | `identity_schema` | str | required | exactly `"dataset-identity/1"` | `IdentityError` | `identity_of`, `verify_identity` (PROPOSED) |
| 2 | `symbol` | str | required | non-empty, uppercase | `IdentityError` | [fetch_bars.py:188](../../scripts/fetch_bars.py#L188); identity |
| 3 | `interval` | str | required | string key of `bars.INTERVAL_MINUTES` | `IdentityError` | [bars.py:36](../../src/bybit_ai_exec/bars.py#L36); identity |
| 4 | `source` | str | required | non-empty | `IdentityError` | identity |
| 5 | `source_id` | str | required | non-empty | `IdentityError` | identity |
| 6 | `venue` | str | required | non-empty | `IdentityError` | identity |
| 7 | `market_category` | str | required | non-empty | `IdentityError` | identity |
| 8 | `parser_name` | str | required | dotted `module.function` | `IdentityError` | identity |
| 9 | `parser_version` | str | required | non-empty | `IdentityError` | identity |
| 10 | `transform` | obj | required | §2a | `IdentityError` | identity |
| 11 | `csv_sha256` | str | required | `^[0-9a-f]{64}$` | `BarSourceError` | **`verify_manifest`** [bars.py:174](../../src/bybit_ai_exec/bars.py#L174); identity |
| 12 | `raw_pages` | int | required | `>= 1`, `bool` refused | `IdentityError` | identity |
| 13 | `raw_pages_sha256` | str | required | `^[0-9a-f]{64}$` | `IdentityError` | identity (PROPOSED) |
| 14 | `raw_sha256` | str | optional | **type only** — `str` or `null`; no format check | `IdentityError` on wrong JSON type | nothing (audit) |
| 15 | `rows` | int | required | `>= 0`, `bool` refused | `IdentityError` | [fetch_bars.py:188](../../scripts/fetch_bars.py#L188), [refresh_bars.py:253](../../scripts/refresh_bars.py#L253); §5 |
| 16 | `first_bar_utc`, `last_bar_utc` | str | optional | **type only** — `str` or `null`; no format check | `IdentityError` on wrong JSON type | [three_methods_v0.py:441–445](../../scripts/three_methods_v0.py#L441) |
| 17 | `csv` | str | optional | **type only** — `str` or `null`; no format check | `IdentityError` on wrong JSON type | none (diagnostic) |
| 18 | `fetched_utc` | str | optional | **type only** — `str` or `null`; no format check | `IdentityError` on wrong JSON type | human audit |
| 19 | `note` | str | optional | **type only** — `str` or `null`; no format check | `IdentityError` on wrong JSON type | human audit |
| 20 | `dataset_identity` | str | required | `^[0-9a-f]{64}$` **and** equals a recomputation | `IdentityError` | `verify_identity` (PROPOSED); §5 |

### 2a. `transform` contract (complete)

**Allowed column names, in this exact order, and no others:** `bar_open_utc`, `open`, `high`, `low`, `close`, `volume`, `turnover`.

C17 — exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "COLS=['bar_open_utc','open','high','low','close','volume','turnover'];chk=lambda t:([] if list(t)==COLS else ['columns_order'])+(['duplicate_columns'] if len(set(t))!=len(t) else [])+(['bad_types'] if not (isinstance(t,(list,tuple)) and all(isinstance(c,str) for c in t)) else []);dpchk=lambda d:['dp_not_int'] if not all(isinstance(v,int) and not isinstance(v,bool) for v in d.values()) else (['dp_out_of_range'] if not all(0<=v<=18 for v in d.values()) else (['timestamp_column_present'] if 'bar_open_utc' in d else (['dp_unknown_column'] if set(d)-set(COLS) else ['ok'])));good={'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8};print('good',chk(COLS),dpchk(good));print('dup',chk(['bar_open_utc','open','high','low','close','volume','volume']),dpchk(good));print('order',chk(['bar_open_utc','high','open','low','close','volume','turnover']),dpchk(good));print('ts_in_dp',chk(COLS),dpchk({**good,'bar_open_utc':0}));print('dp19',chk(COLS),dpchk({**good,'open':19}));print('dp_float',chk(COLS),dpchk({**good,'open':8.0}));print('dp_str',chk(COLS),dpchk({**good,'open':'8'}));print('extra_col_key',chk(COLS),dpchk({**good,'vwap':4}))"
```

```
good [] ['ok']
dup ['columns_order', 'duplicate_columns'] ['ok']
order ['columns_order'] ['ok']
ts_in_dp [] ['timestamp_column_present']
dp19 [] ['dp_out_of_range']
dp_float [] ['dp_not_int']
dp_str [] ['dp_not_int']
extra_col_key [] ['dp_unknown_column']
```

Rules encoded there:

- `columns` is a `list` of `str` equal to exactly `["bar_open_utc","open","high","low","close","volume","turnover"]`. Wrong JSON type (`str`, `dict`, `None`) ⇒ `IdentityError`.
- Duplicate names refused (`duplicate_columns`).
- `decimal_places` is a `dict` with `str` keys and **`int` values only** — `bool` refused, because `isinstance(True,int)` is true in Python, so the test is `isinstance(v,int) and not isinstance(v,bool)`; each value in **`0..18`** inclusive.
- The timestamp column is **excluded** from `decimal_places`; `bar_open_utc` as a key ⇒ `timestamp_column_present`.
- A `decimal_places` key not in `columns[1:]` ⇒ `dp_unknown_column`; a missing key for a numeric column ⇒ `IdentityError`.
- **Extra keys anywhere in `transform` are refused**, not ignored: the key set must equal exactly `{"columns","decimal_places","drop_unclosed_final_bar"}`, and `drop_unclosed_final_bar` must be JSON `true`/`false` (not `0`, `1`, `"true"`).

**Legacy-field contract — one rule, applied to all six.** `first_bar_utc`, `last_bar_utc`, `csv`, `fetched_utc`, `note`, `raw_sha256` are **type-checked only**: the value must be a JSON `str`, or `null` where an existing manifest holds null. There is **no format check** on any of them — no hex test, no timestamp parse, no basename test. None of the six is ever in the identity payload. A wrong JSON type (`int`, `bool`, `list`, `dict`) raises `IdentityError`; a `null` is accepted and preserved.

C30 — **reads real data (read-only)** — which existing manifests hold `null` or lack each field:

```
& .\.venv\Scripts\python.exe --% -c "import glob,json,os;F=['first_bar_utc','last_bar_utc','csv','fetched_utc','note','raw_sha256'];[print(os.path.basename(m).ljust(34),{k:('absent' if k not in (d:=json.load(open(m))) else ('null' if d[k] is None else 'str')) for k in F}) for m in sorted(glob.glob('data/*_manifest.json'))]"
```

```
BTCUSDT_15m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
BTCUSDT_240m_manifest.json         {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
BTCUSDT_60m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
BTCUSDT_BINANCE_5m_manifest.json   {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
BTCUSDT_funding_manifest.json      {'first_bar_utc': 'absent', 'last_bar_utc': 'absent', 'csv': 'absent', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
ETHUSDT_240m_manifest.json         {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
ETHUSDT_60m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
ETHUSDT_funding_manifest.json      {'first_bar_utc': 'absent', 'last_bar_utc': 'absent', 'csv': 'absent', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
SOLUSDT_240m_manifest.json         {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
SOLUSDT_60m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
SOLUSDT_funding_manifest.json      {'first_bar_utc': 'absent', 'last_bar_utc': 'absent', 'csv': 'absent', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
```

Read off C30: **no manifest holds `null`** for any of the six. **Four manifests lack `raw_sha256`** — the three funding manifests and `BTCUSDT_BINANCE_5m_manifest.json`. **Three manifests lack all six** — the three funding manifests. `fetched_utc` and `note` are absent from the Binance manifest as well. The rule therefore has to tolerate absence, which is why the fields are optional and why "type check only" is the whole contract.

**`raw_sha256` made consistent.** Optional because four of eleven manifests lack it (C30). When present it is **type-checked only** — `str` or `null`, no hex test — and it never enters the identity. This is the same rule as the other five legacy fields; there is no special case.

**Dropped:** `content_sha256` (duplicates `csv_sha256`, no consumer), `identity_version` (duplicates `identity_schema`), any nesting.

---

## 3. Identity (A-06 — revised)

### 3(a) Content hash

`csv_sha256` = SHA-256 over the exact CSV bytes the writer produced. C04 — **reads real data (read-only)**:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib,json;b=open('data/BTCUSDT_240m_bars.csv','rb').read();print('bytes',len(b),'crlf',b.count(b'\r\n'),'lf_only',b.count(b'\n')-b.count(b'\r\n'));print('sha256',hashlib.sha256(b).hexdigest());print('manifest',json.load(open('data/BTCUSDT_240m_manifest.json'))['csv_sha256'])"
```

```
bytes 1056515 crlf 14009 lf_only 0
sha256 85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26
manifest 85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26
```

### 3(b) Identity payload — 12 keys, flat

`schema`, `content_sha256`, `raw_pages`, `raw_pages_sha256`, `source`, `source_id`, `venue`, `market_category`, `symbol`, `interval`, `parser{name,version}`, `transform`.

Excluded on purpose: `csv`, `rows`, `fetched_utc`, `note`, `first_bar_utc`, `last_bar_utc`, `raw_sha256`, `dataset_identity` — a rename or a clock tick must not move the identity, the same reasoning as [ledger.py:143–145](../../src/bybit_ai_exec/ledger.py#L143) excluding `dataset_id` from `content_key()`.

### 3(c) Serialisation

Reuses `spec.canonical()` unchanged ([spec.py:53–70](../../src/bybit_ai_exec/spec.py#L53)): keys sorted recursively, `separators=(",", ":")`, `ensure_ascii=True`, UTF-8 bytes, **no trailing newline**; `Decimal` → `str()` at [:56–58](../../src/bybit_ai_exec/spec.py#L56); `spec.digest()` at [:73](../../src/bybit_ai_exec/spec.py#L73).

### 3(d) Decimal rule

**Order:** input must be a `str` (a JSON number has already lost its spelling). Parse with `Decimal`. Then, **before any conversion**, inspect `d.as_tuple()`: (1) `exponent` must be an `int` — a `str` means the value is not finite ⇒ reject; (2) `exponent >= -DP` ⇒ else reject (excess places, never rounded); (3) `-0` normalised to `0`; (4) quantise to `DP`, render with `format(d,"f")`.

**NaN, Infinity, excess places** — C14, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal;DP=8;ok=lambda s:isinstance(Decimal(s).as_tuple().exponent,int) and Decimal(s).as_tuple().exponent>=-DP;[print(repr(c),'valid',ok(c)) for c in ['1.0','1.00','1.00000001','1.000000001']];print('nan_exp',Decimal('NaN').as_tuple().exponent);print('inf_exp',Decimal('Infinity').as_tuple().exponent);print('nan_check_int',isinstance(Decimal('NaN').as_tuple().exponent,int));print('inf_check_int',isinstance(Decimal('Infinity').as_tuple().exponent,int))"
```

```
'1.0' valid True
'1.00' valid True
'1.00000001' valid True
'1.000000001' valid False
nan_exp n
inf_exp F
nan_check_int False
inf_check_int False
```

`n` and `F` are strings, so the `isinstance(..., int)` guard rejects NaN and ±Infinity **before** the range test; without it `Decimal('NaN')` would raise `TypeError` on comparison instead of failing closed with `IdentityError`.

**Non-numeric** — C16, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal;g={'Decimal':Decimal};exec('try:\n Decimal(chr(97)+chr(98)+chr(99))\nexcept Exception as e:\n t=type(e).__name__',g);print('non_numeric_raises',g['t'])"
```

```
non_numeric_raises InvalidOperation
```

**`-0` normalised** — C15, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal;DP=8;sc=Decimal(1).scaleb(-DP);print('neg_zero_raw',format(Decimal('-0.0').quantize(sc),'f'));print('neg_zero_norm',format((Decimal('-0.0')+0).quantize(sc),'f'));print('neg_zero_differs',format(Decimal('-0.0').quantize(sc),'f')!=format(Decimal('0.0').quantize(sc),'f'))"
```

```
neg_zero_raw -0.00000000
neg_zero_norm 0.00000000
neg_zero_differs True
```

Without the `+0`, `-0.0` renders `-0.00000000` and hashes differently from `0.00000000`. The normalisation runs **after** the exponent check, so it cannot rescue an excess-place value.

**Named context — sized to the value, not fixed at 28.** Quantisation runs inside a local context whose precision is computed from the value itself:

```
prec = max(28, digits_before_point + DP + 1)
```

`digits_before_point` is `len(d.as_tuple().digits) + d.as_tuple().exponent`. **11 integer digits plus DP 18 means 29 coefficient digits; precision 30 includes one guard digit.** The `max(28, …)` floor keeps the ordinary case at the familiar default. A fixed `prec = 28` is **not** sufficient: `Decimal.quantize` raises `InvalidOperation` under the default context for this value. C31 prints both outcomes — the failure at the default precision and the success in the sized local context.

C31 — `quantize` called at the default precision 28 and in the sized local context:

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal,localcontext,getcontext;DP=18;s='12345678901.0';d=Decimal(s);t=d.as_tuple();db=len(t.digits)+t.exponent;prec=max(28,db+DP+1);q=Decimal(1).scaleb(-DP);g={'Decimal':Decimal,'localcontext':localcontext,'d':d,'q':q,'DP':DP,'prec':prec,'format':format};exec('try:\n r0=format(d.quantize(q),chr(102))\nexcept Exception as e:\n r0=type(e).__name__\nwith localcontext() as ctx:\n ctx.prec=prec\n r1=format(d.quantize(q),chr(102))',g);print('value',s,'digits_before_point',db,'DP',DP,'prec',prec,'default_prec',getcontext().prec);print('default_prec28',g['r0']);print('sized_context',g['r1'])"
```

```
value 12345678901.0 digits_before_point 11 DP 18 prec 30 default_prec 28
default_prec28 InvalidOperation
sized_context 12345678901.000000000000000000
```

C32 — the same value at DP 18 under the sized local context, with the rendered place count:

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal,localcontext,getcontext;DP=18;s='12345678901.0';d=Decimal(s);t=d.as_tuple();db=len(t.digits)+t.exponent;prec=max(28,db+DP+1);g={'Decimal':Decimal,'localcontext':localcontext,'d':d,'DP':DP,'prec':prec,'format':format};exec('with localcontext() as ctx:\n ctx.prec=prec\n r=format(d.quantize(Decimal(1).scaleb(-DP)),chr(102))',g);print('value',s,'digits_before_point',db,'DP',DP,'prec',prec,'default_prec',getcontext().prec);print('rendered',g['r']);print('places',len(g['r'].split('.')[1]))"
```

```
value 12345678901.0 digits_before_point 11 DP 18 prec 30 default_prec 28
rendered 12345678901.000000000000000000
places 18
```

The rendered value has exactly 18 decimal places and the call does not raise. `rounding` is still never load-bearing: excess places are rejected before quantisation, so the context's rounding mode cannot change a result. The context is sized, not trusted.

**Scope — three statements.** (1) The fixed-place writer applies to **new fetches only**; no existing file in `data/` is rewritten or re-hashed. (2) For existing files the rule **only validates** — it measures places actually present (C05: `[1,1,1,1,3,4]`) and never rewrites. (3) **Ledger rows are unaffected** — `data_sha256` is `None` in 121 of 121 rows (C09), so every row stays under `legacy_key()`.

---

## 4. Synthetic example (A-02, A-07 — revised)

### 4a. CSV format, stated exactly

Writer: [fetch_bars.py:119–129](../../scripts/fetch_bars.py#L119).

- **Header row: yes** — exactly `bar_open_utc,open,high,low,close,volume,turnover`.
- **Timestamp format in the real file: ISO-8601 UTC with `Z`**, from `stamp.strftime("%Y-%m-%dT%H:%M:%SZ")` at [fetch_bars.py:127](../../scripts/fetch_bars.py#L127). **Epoch-ms strings appear only in the manifest** (`first_bar_utc`/`last_bar_utc`), confirmed by C05 and C07.
- **Column order:** timestamp, open, high, low, close, volume, turnover — seven columns.
- **Line terminator: CRLF**, because `csv.writer` is opened with `newline=""` ([fetch_bars.py:122](../../scripts/fetch_bars.py#L122)), which lets `csv` emit `\r\n` on every platform.

C05 — **reads real data (read-only)**:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib,json;sub=open('data/BTCUSDT_240m_bars.csv','rb').read();lines=sub.split(b'\r\n')[:-1];print('rows',len(lines)-1);print('hdr',lines[0].decode());print('first',lines[1].decode());print('last',lines[-1].decode());print('dp_per_col',[max(len(c.split(b'.')[1]) if b'.' in c else 0 for c in (l.split(b',')[i] for l in lines[1:])) for i in [1,2,3,4,5,6]])"
```

```
rows 14008
hdr bar_open_utc,open,high,low,close,volume,turnover
first 2020-07-12T04:00:00Z,9267,9279,9241,9249.5,405.644,3752004.178
last 2026-12-02T16:00:00Z,59675.1,60183.7,59309.8,59778,12885.105,768240909.3904
dp_per_col [1, 1, 1, 1, 3, 4]
```

**The 216-byte CSV the card asks for** — C18, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();csv=b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000\r\n1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000\r\n';print('bytes',len(csv));print('sha256',h(csv));print('crlf',csv.count(b'\r\n'));print(repr(csv))"
```

```
bytes 216
sha256 70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5
crlf 3
b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000\r\n1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000\r\n'
```

The 216-byte form is **epoch-ms stamps with a header and fixed 8-place numerics**. It is reproducible exactly, and it is the example used in §4c.

**Codex's `428e666a…` is reproduced.** My earlier statement that I could not derive it was wrong: I had used `2026-01-01T00:00:00Z` for the first row, but `1767225900000` ms is **`2026-01-01T00:05:00Z`**, not `00:00:00Z`. With the correct stamps the 230-byte ISO CSV hashes to exactly `428e666a…`. C25, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();H='bar_open_utc,open,high,low,close,volume,turnover';R=['2026-01-01T00:05:00Z,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000','2026-01-01T00:15:00Z,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];S=['2026-01-01T00:05:00Z,1.0,2.0,0.50,1.5,10,10','2026-01-01T00:15:00Z,1.5,2.0,0.5,1.5,20,20'];R3=R+['2026-01-01T00:30:00Z,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];E=['1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000','1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];Z=['2026-01-01T00:00:00Z,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000','2026-01-01T00:15:00Z,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];mk=lambda rows,sep:(H+sep+sep.join(rows)+sep).encode();V={'iso_2row_fixed':mk(R,'\r\n'),'iso_2row_sparse':mk(S,'\r\n'),'iso_2row_lf':mk(R,'\n'),'iso_3row_fixed':mk(R3,'\r\n'),'epoch_2row_fixed':mk(E,'\r\n'),'iso_2row_wrong_stamp':mk(Z,'\r\n')};[print(k.ljust(20),len(v),h(v)) for k,v in V.items()];print('any_428e666a',any(h(v).startswith('428e666a') for v in V.values()))"
```

```
iso_2row_fixed       230 428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda
iso_2row_sparse      139 ee30baa179388c8bdafcbc85b208302e137371be7a0818a94cd1922334ef2596
iso_2row_lf          227 234ea3c6f95af3634e238b77d4df56c930fbcca084b0b1caf88ab17baff60686
iso_3row_fixed       320 4374ce670dfffb521072904b70b22ae38a2718751a250cfce857fb68058f9017
epoch_2row_fixed     216 70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5
iso_2row_wrong_stamp 230 6eec95e0ecf6898e9c3201af1576d39bf04bd1e19d143be67dbbe6809fb75546
any_428e666a True
```

The last row is the control: the same 230-byte shape with the **wrong** first stamp (`00:00:00Z`) gives `6eec95e0…`, which is what I reported before. The correct stamp gives `428e666a…`. The epoch-ms stamp `1767225900000` is `2026-01-01T00:05:00Z` — C28b, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import datetime as d;print('1767225600000 ->',d.datetime.fromtimestamp(1767225600000/1000,d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'));print('1767225900000 ->',d.datetime.fromtimestamp(1767225900000/1000,d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'));print('1767226500000 ->',d.datetime.fromtimestamp(1767226500000/1000,d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))"
```

```
1767225600000 -> 2026-01-01T00:00:00Z
1767225900000 -> 2026-01-01T00:05:00Z
1767226500000 -> 2026-01-01T00:15:00Z
```

**Why 216 and 230 differ by exactly 14** — C27, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "print('epoch_stamp_len',len('1767225900000'));print('iso_stamp_len',len('2026-01-01T00:05:00Z'));print('delta_per_row',len('2026-01-01T00:05:00Z')-len('1767225900000'));print('216_plus_2_rows',216+2*(len('2026-01-01T00:05:00Z')-len('1767225900000')))"
```

```
epoch_stamp_len 13
iso_stamp_len 20
delta_per_row 7
216_plus_2_rows 230
```

### 4b. Every digest, from a shown command

**Pages** — C20, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();p1=b'[[\"1767226500000\",\"1.5\",\"2.0\",\"0.5\",\"1.5\",\"20\",\"20\"]]';p2=b'[[\"1767225600000\",\"1.0\",\"2.0\",\"0.50\",\"1.5\",\"10\",\"10\"]]';print('p1_bytes',len(p1),'p1_sha256',h(p1));print('p2_bytes',len(p2),'p2_sha256',h(p2));print('raw_sha256',h(p1+p2));print('raw_pages_sha256',h((lambda hs:('['+','.join('\"'+x+'\"' for x in hs)+']').encode())([h(p1),h(p2)])))"
```

```
p1_bytes 53 p1_sha256 f42e9206511eb7dbb2abb261f786cccbb38de297c519a851cce959d240f9a207
p2_bytes 54 p2_sha256 ad29599d198136267ce8afcb608ff1516ff5f34367c78a6f72a439f99788bbd6
raw_sha256 ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2
raw_pages_sha256 636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9
```

**Transform** — C22, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,json;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};print('transform_json',canonical(T).decode());print('transform_sha256',h(canonical(T)));print('transform_bytes',len(canonical(T)))"
```

```
transform_json {"columns":["bar_open_utc","open","high","low","close","volume","turnover"],"decimal_places":{"close":8,"high":8,"low":8,"open":8,"turnover":8,"volume":8},"drop_unclosed_final_bar":true}
transform_sha256 01bbfdaaab81961de958f106e6f121746c003ce6209faf5aa33a2829b24da469
transform_bytes 186
```

**Payload and identity for the 216-byte example** — C21, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,json;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};P={'schema':'dataset-identity/1','content_sha256':'70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5','raw_pages':2,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','symbol':'BTCUSDT','interval':'15','parser':{'name':'fetch_bars.write_csv','version':'1'},'transform':T};print('payload_json',canonical(P).decode());print('payload_bytes',len(canonical(P)));print('dataset_identity',h(canonical(P)))"
```

```
payload_json {"content_sha256":"70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5","interval":"15","market_category":"linear","parser":{"name":"fetch_bars.write_csv","version":"1"},"raw_pages":2,"raw_pages_sha256":"636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9","schema":"dataset-identity/1","source":"https://api.bybit.com/v5/market/kline","source_id":"bybit-v5-kline","symbol":"BTCUSDT","transform":{"columns":["bar_open_utc","open","high","low","close","volume","turnover"],"decimal_places":{"close":8,"high":8,"low":8,"open":8,"turnover":8,"volume":8},"drop_unclosed_final_bar":true},"venue":"bybit"}
payload_bytes 625
dataset_identity 21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6
```

The two raw hashes are **different values for different constructions**, and both appear in the manifest: `raw_sha256` = `sha256(page1 + page2)` = `ccd2de6e…1ef2`; `raw_pages_sha256` = `sha256(canonical([page1_sha256, page2_sha256]))` = `636eae2d…47d9`. The identity uses only the latter.

### 4c. The complete manifest, printed and recomputed from the printed text

C19 — exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,json;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();csv=b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000\r\n1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000\r\n';T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};M={'identity_schema':'dataset-identity/1','symbol':'BTCUSDT','interval':'15','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','rows':2,'first_bar_utc':'1767225900000','last_bar_utc':'1767226500000','csv':'SYNTH_BTCUSDT_15m_bars.csv','csv_sha256':h(csv),'raw_pages':2,'raw_sha256':'ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2','raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','parser_name':'fetch_bars.write_csv','parser_version':'1','transform':T,'fetched_utc':'2026-12-01T00:00:00Z','note':'synthetic fixture','dataset_identity':'21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6'};print(json.dumps(M,indent=2));b=json.loads(json.dumps(M,indent=2));P={'schema':b['identity_schema'],'content_sha256':b['csv_sha256'],'raw_pages':b['raw_pages'],'raw_pages_sha256':b['raw_pages_sha256'],'source':b['source'],'source_id':b['source_id'],'venue':b['venue'],'market_category':b['market_category'],'symbol':b['symbol'],'interval':b['interval'],'parser':{'name':b['parser_name'],'version':b['parser_version']},'transform':b['transform']};print('csv_bytes',len(csv),'csv_sha256',M['csv_sha256']);print('recomputed',h(canonical(P)));print('matches',h(canonical(P))==b['dataset_identity']);print('payload_bytes',len(canonical(P)))"
```

```
{
  "identity_schema": "dataset-identity/1",
  "symbol": "BTCUSDT",
  "interval": "15",
  "source": "https://api.bybit.com/v5/market/kline",
  "source_id": "bybit-v5-kline",
  "venue": "bybit",
  "market_category": "linear",
  "rows": 2,
  "first_bar_utc": "1767225900000",
  "last_bar_utc": "1767226500000",
  "csv": "SYNTH_BTCUSDT_15m_bars.csv",
  "csv_sha256": "70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5",
  "raw_pages": 2,
  "raw_sha256": "ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2",
  "raw_pages_sha256": "636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9",
  "parser_name": "fetch_bars.write_csv",
  "parser_version": "1",
  "transform": {
    "columns": [
      "bar_open_utc",
      "open",
      "high",
      "low",
      "close",
      "volume",
      "turnover"
    ],
    "decimal_places": {
      "open": 8,
      "high": 8,
      "low": 8,
      "close": 8,
      "volume": 8,
      "turnover": 8
    },
    "drop_unclosed_final_bar": true
  },
  "fetched_utc": "2026-12-01T00:00:00Z",
  "note": "synthetic fixture",
  "dataset_identity": "21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6"
}
csv_bytes 216 csv_sha256 70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5
recomputed 21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6
matches True
payload_bytes 625
```

### 4d. The same example in the format the real writer emits

C24 — exact command and output (230-byte ISO CSV built through `csv.writer`, then its identity):

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,csv,io;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();buf=io.StringIO();w=csv.writer(buf);w.writerow(['bar_open_utc','open','high','low','close','volume','turnover']);w.writerow(['2026-01-01T00:05:00Z','1.00000000','2.00000000','0.50000000','1.50000000','10.00000000','10.00000000']);w.writerow(['2026-01-01T00:15:00Z','1.50000000','2.00000000','0.50000000','1.50000000','20.00000000','20.00000000']);cb=buf.getvalue().encode();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};P={'schema':'dataset-identity/1','content_sha256':h(cb),'raw_pages':2,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','symbol':'BTCUSDT','interval':'15','parser':{'name':'fetch_bars.write_csv','version':'1'},'transform':T};print('csv_bytes',len(cb),'crlf',cb.count(b'\r\n'));print('csv_sha256',h(cb));print('payload_bytes',len(canonical(P)));print('dataset_identity',h(canonical(P)))"
```

```
csv_bytes 230 crlf 3
csv_sha256 428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda
payload_bytes 625
dataset_identity 7a317e94672b7101a5c25d4ceb488de9eec7bcbbed4795f6b89d23265f08d9f7
```

The 230-byte ISO CSV hashes to `428e666a…` — the digest Codex reported — and its identity is `7a317e94…d9f7`. The 216-byte epoch-ms CSV of §4c hashes to `70c3f9c1…a10e5` with identity `21aec7c7…488b6`. Both are reproducible; they are different files.

### 4e. Sensitivity — every provenance field moves the identity

C23b, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda p:hashlib.sha256(canonical(p)).hexdigest();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};b={'schema':'dataset-identity/1','content_sha256':'428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda','raw_pages':2,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','symbol':'BTCUSDT','interval':'15','parser':{'name':'fetch_bars.write_csv','version':'1'},'transform':T};base=h(b);muts=[('schema',{**b,'schema':'dataset-identity/2'}),('content_sha256',{**b,'content_sha256':'428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fdb'}),('raw_pages',{**b,'raw_pages':3}),('raw_pages_sha256',{**b,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d8'}),('source',{**b,'source':'https://example.invalid/kline'}),('source_id',{**b,'source_id':'binance-v3-klines'}),('venue',{**b,'venue':'binance'}),('market_category',{**b,'market_category':'spot'}),('symbol',{**b,'symbol':'ETHUSDT'}),('interval',{**b,'interval':'60'}),('parser.name',{**b,'parser':{'name':'refresh_bars.write_csv','version':'1'}}),('parser.version',{**b,'parser':{'name':'fetch_bars.write_csv','version':'2'}}),('transform.decimal_places',{**b,'transform':{**T,'decimal_places':{**T['decimal_places'],'open':6}}}),('transform.drop_unclosed_final_bar',{**b,'transform':{**T,'drop_unclosed_final_bar':False}}),('transform.columns',{**b,'transform':{**T,'columns':['bar_open_utc','open','high','low','close','volume']}})];print('base',base);[print(k.ljust(34),'SAME' if h(p)==base else 'differs',h(p)[:16]) for k,p in muts]"
```

```
base 7a317e94672b7101a5c25d4ceb488de9eec7bcbbed4795f6b89d23265f08d9f7
schema                             differs fa52148097c73eec
content_sha256                     differs 9bcfbf049c9696e3
raw_pages                          differs c6a37f357b9a9639
raw_pages_sha256                   differs 773b07efbc1bed43
source                             differs 425b78e81893bcdf
source_id                          differs ff9d42cac61cc3c0
venue                              differs 78b709329e3e25e6
market_category                    differs 166429cc91025ea6
symbol                             differs 0131573ee736eab4
interval                           differs 74f9a248085040a7
parser.name                        differs c37b6c900b491393
parser.version                     differs 92e9df09c67c157a
transform.decimal_places           differs 07b4e449b67a9f03
transform.drop_unclosed_final_bar  differs 420905afa668282a
transform.columns                  differs f91174b3c4bce217
```

**Real-data cross-check** — C06, **reads real data (read-only)**:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;from decimal import Decimal;DP=8;s=Decimal(1).scaleb(-DP);rows=[l.split(',') for l in open('data/BTCUSDT_240m_bars.csv').read().splitlines()[1:]];out=['bar_open_utc,open,high,low,close,volume,turnover']+[','.join([r[0]]+[format(Decimal(x).quantize(s),'f') for x in r[1:]]) for r in rows];b=('\n'.join(out)+'\n').encode();print('rows',len(rows),'canonical_bytes',len(b),'canonical_sha256',hashlib.sha256(b).hexdigest())"
```

```
rows 14008 canonical_bytes 1610830 canonical_sha256 0524fe8aa81d8ec1f97f17ed97d28aa66ea46f41a2b6de383d370db01f92801a
```

---

## 5. T-I9 (A-05 — unchanged core; A-11 additions in 5c/5e)

### 5a. Facts

C07 — **reads real data (read-only)**:

```
& .\.venv\Scripts\python.exe --% -c "import json,subprocess;old=json.loads(subprocess.run(['git','show','3eb18a7:data/BTCUSDT_240m_manifest.json'],capture_output=True,text=True).stdout);cur=json.load(open('data/BTCUSDT_240m_manifest.json'));print('old_rows',old['rows'],'cur_rows',cur['rows'],'drift',cur['rows']-old['rows']);print('old_csv_sha256',old['csv_sha256']);print('cur_csv_sha256',cur['csv_sha256']);print('old_raw_pages',old['raw_pages'],'cur_raw_pages',cur['raw_pages'])"
```

```
old_rows 13999 cur_rows 14008 drift 9
old_csv_sha256 a7141e8aff927efd6dca9e088157770bfa803162f2523f84fd0f95dd93da0d83
cur_csv_sha256 85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26
old_raw_pages 14 cur_raw_pages 15
```

### 5b. Boundary-blindness, proved by the split demo

C08, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();p1=b'[[\"1767226500000\",\"1.5\",\"2.0\",\"0.5\",\"1.5\",\"20\",\"20\"]]';p2=b'[[\"1767225600000\",\"1.0\",\"2.0\",\"0.50\",\"1.5\",\"10\",\"10\"]]';X=p1+p2;A=X[:100];B=X[100:];comp=lambda hs:h(('['+','.join('\"'+x+'\"' for x in hs)+']').encode());print('concatsha_two_pages',h(p1+p2));print('concatsha_split_at_100',h(A+B));print('concat_blind',h(p1+p2)==h(A+B));print('composite_two_pages',comp([h(p1),h(p2)]));print('composite_split_at_100',comp([h(A),h(B)]));print('composite_sees_boundary',comp([h(p1),h(p2)])!=comp([h(A),h(B)]));print('composite_reversed',comp([h(p2),h(p1)]))"
```

```
concatsha_two_pages ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2
concatsha_split_at_100 ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2
concat_blind True
composite_two_pages 636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9
composite_split_at_100 4901dab194018481ec9b07327ef6a1d8bae752266b906cfbb9b927e57a0ef08b
composite_sees_boundary True
composite_reversed 790784eea268ebccb590295610055eeefdae16b297e3972a8762f29dbd36080f
```

The evidence is the **split**, not the reversal: identical bytes cut at byte 100 give one `raw_sha256` and two different `raw_pages_sha256`.

### 5c. The line-ending defect and the rule `data/*_bars.csv text eol=crlf`

C01, exact command and output:

```
git --no-pager ls-files "data/*_bars.csv"; "---"; git --no-pager ls-files --eol "data/*_bars.csv"; "---"; git --no-pager check-ignore -v "data/BTCUSDT_BINANCE_5m_bars.csv"; "---"; git --no-pager config --get core.autocrlf
```

```
data/BTCUSDT_15m_bars.csv
data/BTCUSDT_240m_bars.csv
data/BTCUSDT_60m_bars.csv
data/ETHUSDT_240m_bars.csv
data/ETHUSDT_60m_bars.csv
data/SOLUSDT_240m_bars.csv
data/SOLUSDT_60m_bars.csv
---
i/lf    w/crlf  attr/                 	data/BTCUSDT_15m_bars.csv
i/lf    w/crlf  attr/                 	data/BTCUSDT_240m_bars.csv
i/lf    w/crlf  attr/                 	data/BTCUSDT_60m_bars.csv
i/lf    w/crlf  attr/                 	data/ETHUSDT_240m_bars.csv
i/lf    w/crlf  attr/                 	data/ETHUSDT_60m_bars.csv
i/lf    w/crlf  attr/                 	data/SOLUSDT_240m_bars.csv
i/lf    w/crlf  attr/                 	data/SOLUSDT_60m_bars.csv
---
.gitignore:46:data/BTCUSDT_BINANCE_5m_bars.csv	data/BTCUSDT_BINANCE_5m_bars.csv
---
true
```

Blobs are LF in the index, the checkout is CRLF, `core.autocrlf=true`, and no attribute rule exists (`attr/` empty). The defect, named plainly: **the hash a manifest records is the hash of the checked-out bytes, not of the committed blob**, so a clone with `core.autocrlf=false`, a Linux CI checkout or `git archive` produces LF files and `verify_manifest` fails on a file nobody edited.

**One command converts all seven HEAD blobs LF→CRLF and compares each with its manifest** — C10, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import subprocess,hashlib,json;cl=lambda b:hashlib.sha256(b.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')).hexdigest();g=lambda n:(lambda b,m:(n,hashlib.sha256(b).hexdigest(),cl(b),m['csv_sha256'],cl(b)==m['csv_sha256'],m['rows']))(subprocess.run(['git','show','HEAD:data/'+n+'_bars.csv'],capture_output=True).stdout,json.load(open('data/'+n+'_manifest.json')));names=['BTCUSDT_15m','BTCUSDT_240m','BTCUSDT_60m','ETHUSDT_240m','ETHUSDT_60m','SOLUSDT_240m','SOLUSDT_60m'];res=[g(n) for n in names];[print('%-14s blob=%s crlf=%s manifest=%s match=%s rows=%s'%r) for r in res];print('all_match',all(r[4] for r in res))"
```

```
BTCUSDT_15m    blob=58b1462339e0d131e64358731bb9afa907b6aaa34a6f6f95a4c06a65a3b90caa crlf=6a713ef45f6825b0da1a212212af07c886dd5a8c5ab408250a0aef6a5ac5419d manifest=6a713ef45f6825b0da1a212212af07c886dd5a8c5ab408250a0aef6a5ac5419d match=True rows=38999
BTCUSDT_240m   blob=1999fa9427ac5475e64b81d9d10efa386a36248c66bec337569fd4e165d72791 crlf=85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26 manifest=85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26 match=True rows=14008
BTCUSDT_60m    blob=ccd2cff690ee2793b88100510a3800f7f960bca3167c01a3f6dae732952b7983 crlf=3ec74e557a8155ed875790523fa2190f3ff0c45d49f4ec85a82a31686bbaedba manifest=3ec74e557a8155ed875790523fa2190f3ff0c45d49f4ec85a82a31686bbaedba match=True rows=52999
ETHUSDT_240m   blob=ff0639618780446a749742eff4a06e8a79d8b2d2268b74d146acad4cc3006ddc crlf=40409ee3ba4667dc7c76af848b36151d377d06ce9e0969a615b5ee9fdd40da9b manifest=40409ee3ba4667dc7c76af848b36151d377d06ce9e0969a615b5ee9fdd40da9b match=True rows=12524
ETHUSDT_60m    blob=95872458a0598522ef63071b3687637acff1ce1e8bf84a90543f1cbe00f2c2b8 crlf=64c526ffa1bb271f04ab72ef760e375ce8d14b47e3e589b183093ea01675adab manifest=64c526ffa1bb271f04ab72ef760e375ce8d14b47e3e589b183093ea01675adab match=True rows=50096
SOLUSDT_240m   blob=d568774db8eeab748f9d75cad6362581eec15ce679f669220d50f1f870af91f5 crlf=6f5b37e28126fda490a1baab755ce840598ffbf627938c4e05715907b9ac8e47 manifest=6f5b37e28126fda490a1baab755ce840598ffbf627938c4e05715907b9ac8e47 match=True rows=11240
SOLUSDT_60m    blob=e5f8eb72f89d9f4a92222c1ca8b11d96d4cbeff63d0fd28492845a0f152c969f crlf=fe172ed6969b7fc056a1c9dcc5369e968cf894fd4ab8106ea5df6e9b6c828a76 manifest=fe172ed6969b7fc056a1c9dcc5369e968cf894fd4ab8106ea5df6e9b6c828a76 match=True rows=44960
all_match True
```

So `text eol=crlf` reproduces every tracked manifest hash from the committed blob, on every platform, with **no data change and no blob change**.

**The Binance bar CSV must be excluded.** It is gitignored at `.gitignore:46` (C01) **and it is LF**. C11, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import fnmatch,hashlib,json;wide='data/*_bars.csv';print('wide_matches_binance',fnmatch.fnmatch('data/BTCUSDT_BINANCE_5m_bars.csv',wide));b=open('data/BTCUSDT_BINANCE_5m_bars.csv','rb').read();m=json.load(open('data/BTCUSDT_BINANCE_5m_manifest.json'));crlf=b.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n');print('binance_on_disk_sha',hashlib.sha256(b).hexdigest());print('binance_manifest_sha',m['csv_sha256']);print('binance_crlf_sha',hashlib.sha256(crlf).hexdigest());print('would_break_if_forced_crlf',hashlib.sha256(crlf).hexdigest()!=m['csv_sha256'])"
```

```
wide_matches_binance True
binance_on_disk_sha 21396909801b383f0fdcf2078ddce107526ec79523ddbab1728b2690bb4fe34c
binance_manifest_sha 21396909801b383f0fdcf2078ddce107526ec79523ddbab1728b2690bb4fe34c
binance_crlf_sha b4c5d5878a5467ec994b63d3b88ac2c0ed309ec3994d63a6945ac8a123160f64
would_break_if_forced_crlf True
```

`data/*_bars.csv` **does** match the Binance file, and forcing CRLF on it would break its manifest (`b4c5d587…` ≠ `21396909…`). Being gitignored does not exempt it from attribute matching. The rule is therefore narrowed to the seven tracked bar CSVs by requiring the interval segment:

```
data/*USDT_[0-9]*m_bars.csv text eol=crlf
```

C33 — non-writing check that the narrowed pattern matches exactly the seven tracked bar CSVs and excludes the Binance file:

```
& .\.venv\Scripts\python.exe --% -c "import fnmatch,glob,subprocess;pat='data/*USDT_[0-9]*m_bars.csv';tracked=subprocess.run(['git','ls-files','data/*_bars.csv'],capture_output=True,text=True).stdout.split();ondisk=sorted(glob.glob('data/*_bars.csv'));print('pattern',pat);print('tracked_matching',[f for f in tracked if fnmatch.fnmatch(f,pat)]);print('tracked_not_matching',[f for f in tracked if not fnmatch.fnmatch(f,pat)]);print('ondisk_matching',[f for f in ondisk if fnmatch.fnmatch(f,pat)]);print('ondisk_not_matching',[f for f in ondisk if not fnmatch.fnmatch(f,pat)]);print('binance_matches',fnmatch.fnmatch('data/BTCUSDT_BINANCE_5m_bars.csv',pat))"
```

```
pattern data/*USDT_[0-9]*m_bars.csv
tracked_matching ['data/BTCUSDT_15m_bars.csv', 'data/BTCUSDT_240m_bars.csv', 'data/BTCUSDT_60m_bars.csv', 'data/ETHUSDT_240m_bars.csv', 'data/ETHUSDT_60m_bars.csv', 'data/SOLUSDT_240m_bars.csv', 'data/SOLUSDT_60m_bars.csv']
tracked_not_matching []
ondisk_matching ['data\\BTCUSDT_15m_bars.csv', 'data\\BTCUSDT_240m_bars.csv', 'data\\BTCUSDT_60m_bars.csv', 'data\\ETHUSDT_240m_bars.csv', 'data\\ETHUSDT_60m_bars.csv', 'data\\SOLUSDT_240m_bars.csv', 'data\\SOLUSDT_60m_bars.csv']
ondisk_not_matching ['data\\BTCUSDT_BINANCE_5m_bars.csv']
binance_matches False
```

The pattern matches all seven tracked bar CSVs, matches nothing else on disk, and `binance_matches False` — the `_BINANCE_` segment has no `[0-9]` before `m_bars.csv`, so the single rule excludes it with no second line and no `!` negation. The proposed file is therefore one line:

```
data/*USDT_[0-9]*m_bars.csv text eol=crlf
```

**No attribute probe is run in this revision.** An earlier revision wrote a temporary attributes file under `%TEMP%` and ran `git check-attr` against it; that file has been deleted and the check is not repeated. The evidence for the rule is C10, which converts each HEAD blob LF→CRLF **in memory** and compares the resulting hash with the manifest — no file is written and no working-tree byte is touched. C10's `all_match True` is the proof; an empty `git status` is not, because `git status` compares the index against the working tree and would stay silent about a rule that changed bytes on a future checkout.

### 5d. Detection procedure (PROPOSED, read-only; detection only)

1. **Pin check** — `data_sha256` `None` ⇒ **UNPINNED**. Present state: 121 rows, 0 pinned, 8 distinct `(dataset_id, spec_sha256)` pairs (C09).
2. **Row-count check** — result's bar count vs manifest `rows`; `13,999 ≠ 14,008` ⇒ **DRIFT**.
3. **Content check** — recompute SHA-256 vs pinned `data_sha256`; mismatch ⇒ **DRIFT**.
4. **Identity check** — recompute payload digest vs `dataset_identity`; mismatch ⇒ **TAMPERED**.
5. **Report only** — no re-run, no ledger write, no change to [ledger.py:383](../../src/bybit_ai_exec/ledger.py#L383).

C09 — **reads real data (read-only)**:

```
& .\.venv\Scripts\python.exe --% -c "import json;rows=[json.loads(l) for l in open('docs/evidence/trials.jsonl') if l.strip()];print('ledger_rows',len(rows));print('with_data_sha256',sum(1 for r in rows if r.get('data_sha256')));print('distinct_legacy_pairs',len({(r['dataset_id'],r['spec_sha256']) for r in rows}));import hashlib;r=rows[0];p=tuple(sorted((str(k),str(v)) for k,v in dict(tuple(tuple(x) for x in r.get('params',[]))).items()));blob=json.dumps({'dataset_id':r['dataset_id'],'rule':r['rule'],'params':[list(x) for x in p],'spec_sha256':r['spec_sha256']},sort_keys=True,separators=(',',':')).encode();print('row0_dataset_id',r['dataset_id']);print('row0_rule',r['rule']);print('row0_legacy_key',hashlib.sha256(blob).hexdigest())"
```

```
ledger_rows 121
with_data_sha256 0
distinct_legacy_pairs 8
row0_dataset_id btcusdt-2025-10-20-2026-11-30-m15
row0_rule hourly_box_sweep
row0_legacy_key 5a21a8aa7bd3547aa38a22e7c6a9d3b62cb8b38a0838225a2c87bdec2025dd57
```

### 5e. `verify_manifest` call sites — repo-wide search (replaces the funding claim)

C13, exact command and output:

```
& .\.venv\Scripts\python.exe --% -c "import glob;hits=sorted(f for f in glob.glob('scripts/*.py')+glob.glob('src/bybit_ai_exec/**/*.py',recursive=True)+glob.glob('tests/*.py') if 'verify_manifest' in open(f,encoding='utf-8').read());print('files_with_verify_manifest',hits);print('fetch_funding_has_it','verify_manifest' in open('scripts/fetch_funding.py').read())"
```

```
files_with_verify_manifest ['src/bybit_ai_exec\\bars.py', 'src/bybit_ai_exec\\operate.py', 'tests\\test_bars.py']
fetch_funding_has_it False
```

Repo-wide, only three Python files mention `verify_manifest`: the definition, the single production caller, and the tests. No script writes or reads a manifest through it.

---

## 6. Tests (A-04, A-06 — revised)

`tests/test_dataset_identity.py`, synthetic, no network.

| # | Test | Asserts |
|---|---|---|
| T1 | `test_decimal_inputs_share_one_identity` | both spellings render to the same bytes; `csv_sha256 70c3f9c1…a10e5`, identity `21aec7c7…488b6` |
| T2 | `test_excess_decimal_places_are_rejected` | `1.000000001` ⇒ `IdentityError`; `1.00000001` accepted (C14) |
| T3 | `test_every_provenance_field_changes_identity` | the 15 mutations of C23b each differ |
| T4 | `test_rename_does_not_change_identity` | payload excludes `csv`; two names give one identity |
| T5 | `test_verify_manifest_passes_on_old_and_new` | extends [test_bars.py:145](../../tests/test_bars.py#L145); real function |
| T6 | `test_row_count_drift_is_detected` | 13,999 vs 14,008 ⇒ DRIFT |
| T7 | `test_ledger_identity_of_is_unchanged` | row 0 ⇒ `5a21a8aa…dd57` |
| T8 | `test_raw_pages_sha256_is_boundary_sensitive` | C08 split case |
| T9 | `test_canonical_serialisation_is_stable` | twice-identical, no trailing newline |
| T10 | `test_identity_is_recomputed_not_trusted` | TAMPERED |
| T11 | `test_required_fields_are_refused_when_missing` | 13 required keys, one at a time |
| T12 | `test_identity_schema_version_is_pinned` | `dataset-identity/2` refused |
| T13 | `test_crlf_blob_and_worktree_are_distinguished` | blob LF vs worktree CRLF vs manifest |
| T14 | `test_nan_is_rejected` | `"NaN"` ⇒ `IdentityError`, not `TypeError` (C14) |
| T15 | `test_infinity_is_rejected` | `"Infinity"`, `"-Infinity"` ⇒ `IdentityError` (C14) |
| T16 | `test_non_numeric_is_rejected` | `"abc"`, `""`, `"1,5"` ⇒ `InvalidOperation` mapped to `IdentityError` (C16) |
| T17 | `test_negative_zero_normalises_to_zero` | `-0.0` and `0.0` give one identity (C15) |
| T18 | `test_decimal_context_is_not_load_bearing` | with `prec=6` set globally, DP=8 output is unchanged or the writer refuses |
| T19 | `test_transform_column_contract` | C17's eight sub-cases |
| T20 | `test_transform_rejects_extra_keys` | an extra key in `transform` raises |
| T21 | `test_legacy_fields_are_type_checked_only` | each of the six accepts `str` and `null`, rejects `int`/`bool`/`list`/`dict`; a malformed `raw_sha256` such as `"zz"` is **accepted** (no format check) (C30) |
| T22 | `test_iso_and_epoch_examples_are_distinct` | the 230-byte ISO CSV ⇒ `428e666a…` / `7a317e94…`; the 216-byte epoch-ms CSV ⇒ `70c3f9c1…` / `21aec7c7…` (C24, C18) |
| T23 | `test_large_value_quantises_at_dp18` | `12345678901.0` at DP 18 renders `12345678901.000000000000000000` under `prec = max(28, digits_before_point + DP + 1)`; the same call under the default `prec = 28` raises `InvalidOperation` (C31, C32) |
| T24 | `test_context_precision_is_sized_not_fixed` | a value whose coefficient needs more than 28 digits succeeds; the writer never relies on the ambient context |

---

## 7. File scope (A-10 — revised)

**Create**

- `D:\Bybit Scalping\src\bybit_ai_exec\dataset_identity.py` — projection, `raw_pages_sha256`, decimal validation/normalisation/rendering, `identity_of`, `verify_identity`, `IdentityError`. Imports `spec.canonical`/`spec.digest`; modifies neither.
- `D:\Bybit Scalping\tests\test_dataset_identity.py` — T1–T24.
- `D:\Bybit Scalping\.gitattributes` — owner approval; the single line of §5c.

**Change — writers, for new fetches only**

- `D:\Bybit Scalping\scripts\fetch_bars.py`
  - **`write_csv()` at [119–129](../../scripts/fetch_bars.py#L119)** — the CSV writer itself. Gains fixed-place rendering and NaN/Infinity/excess rejection. This is the only CSV writer: `refresh_bars` imports it ([refresh_bars.py:49](../../scripts/refresh_bars.py#L49) `from fetch_bars import FetchError, fetch_range, write_csv`) and calls it at [refresh_bars.py:217](../../scripts/refresh_bars.py#L217), so **there is no second writer to change**.
  - `write_manifest()` at [141–164](../../scripts/fetch_bars.py#L141) — add the new keys; existing keys untouched.
- `D:\Bybit Scalping\scripts\refresh_bars.py` — `build_manifest()` [175–191](../../scripts/refresh_bars.py#L175), same additions; staging → validate → `os.replace` order [217–233](../../scripts/refresh_bars.py#L217) **unchanged**.
- `D:\Bybit Scalping\docs\07-reference\DATA_DICTIONARY.md` — [49–66](../../docs/07-reference/DATA_DICTIONARY.md#L49) gains rows; existing rows untouched, including `raw_sha256` at [:60](../../docs/07-reference/DATA_DICTIONARY.md#L60).

**Must not change:** `bars.py`, `operate.py`, `spec.py`, `ledger.py`, `fetch_funding.py`, `build_m5_from_binance.py`, `three_methods_v0.py`, anything under `data/`, `docs/evidence/trials.jsonl`.

**Owner approval needed**

1. `raw_pages_sha256` added alongside `raw_sha256`.
2. Common core + source extras vs one record per family.
3. Timestamp representation: CSV is ISO-8601 `Z`; manifest `first_bar_utc`/`last_bar_utc` are epoch-ms strings (C05, C07); fixed per `source_id` (proposed), outside the identity.
4. Whether `dataset_identity` becomes `Trial.data_sha256` (proposed, not decided — [ledger.py:62](../../src/bybit_ai_exec/ledger.py#L62) reads that field as the bars' content hash).
5. The `.gitattributes` single-line rule `data/*USDT_[0-9]*m_bars.csv text eol=crlf`, as its own change, no renormalise.
6. `write_csv()` behaviour change: it alters bytes produced by **future** fetches, so `parser_version` bumps to `"2"` and every post-01A manifest records it.

**Dependents (card naming)**

| Mission | Needs from 01A |
|---|---|
| **01B raw storage** | page-boundary contract (`raw_pages_sha256` input shape), `raw_pages`, `source_id`, `venue`, `market_category` |
| **01C exposure** | nothing structural; the identity sits beside the pinned hash at [OD3_EXPOSURE_AUDIT.md:28](../../docs/06-plans/OD3_EXPOSURE_AUDIT.md#L28) |
| **01D receipts** | `dataset_identity` as the single value a receipt quotes, plus `parser_version` so a receipt names the code that wrote the bytes |
| **01E access separation** | the read-only verdict vocabulary of §5d and the decision on `Trial.data_sha256` |
| **01F lineage** | the payload field-by-field (§3b) and the `UNPINNED`/`DRIFT`/`TAMPERED` outcomes, so a lineage edge can be recorded without a re-run |

---

## 8. Claims (A-11 — revised)

| Claim | Evidence | Status |
|---|---|---|
| `verify_manifest()` checks only top-level `csv_sha256` | [bars.py:154](../../src/bybit_ai_exec/bars.py#L154), [:174](../../src/bybit_ai_exec/bars.py#L174) | IMPLEMENTED |
| `operate.py` calls it before a session | [operate.py:38](../../src/bybit_ai_exec/operate.py#L38), [:444](../../src/bybit_ai_exec/operate.py#L444) | IMPLEMENTED |
| Manifest path derives from the CSV stem | [operate.py:440–441](../../src/bybit_ai_exec/operate.py#L440) | IMPLEMENTED |
| Bybit manifests record `raw_sha256` = concatenation hash | [fetch_bars.py:160](../../scripts/fetch_bars.py#L160), [refresh_bars.py:189](../../scripts/refresh_bars.py#L189) | IMPLEMENTED |
| That hash is **boundary-blind** — same bytes, different split, same digest | C08: `concat_blind True`; composites `636eae2d…` vs `4901dab1…` | IMPLEMENTED (measured) |
| The Binance proxy records `csv_sha256` and `script_version` | [build_m5_from_binance.py:164–165](../../scripts/build_m5_from_binance.py#L164) | IMPLEMENTED |
| `refresh_bars` writes staging, validates, `os.replace`, manifest first | [refresh_bars.py:217–233](../../scripts/refresh_bars.py#L217) | IMPLEMENTED |
| `refresh_bars` has **no** CSV writer of its own — it imports `write_csv` | [refresh_bars.py:49](../../scripts/refresh_bars.py#L49), call [:217](../../scripts/refresh_bars.py#L217) | IMPLEMENTED |
| `write_csv()` emits a header and ISO-8601 `Z` timestamps with CRLF | [fetch_bars.py:119–129](../../scripts/fetch_bars.py#L119), [:127](../../scripts/fetch_bars.py#L127); C05 | IMPLEMENTED |
| Real 240m CSV is CRLF, ISO-stamped, 14,008 rows, `[1,1,1,1,3,4]` places | C04, C05 | IMPLEMENTED (measured) |
| `Trial.data_sha256` optional, lowercase 64-hex | [ledger.py:77](../../src/bybit_ai_exec/ledger.py#L77), [:91–101](../../src/bybit_ai_exec/ledger.py#L91) | IMPLEMENTED |
| `identity_of()` falls back to `legacy_key()` | [ledger.py:383](../../src/bybit_ai_exec/ledger.py#L383), [:393–394](../../src/bybit_ai_exec/ledger.py#L393) | IMPLEMENTED |
| `content_key()` excludes `dataset_id` | [ledger.py:134](../../src/bybit_ai_exec/ledger.py#L134), [:143–145](../../src/bybit_ai_exec/ledger.py#L143) | IMPLEMENTED |
| `spec.canonical()` sorted, `(",",":")`, `ensure_ascii`, UTF-8 | [spec.py:53–70](../../src/bybit_ai_exec/spec.py#L53) | IMPLEMENTED |
| `bars.INTERVAL_MINUTES` has string keys | [bars.py:36](../../src/bybit_ai_exec/bars.py#L36) | IMPLEMENTED |
| Seven bar CSVs are tracked; the three funding manifests have **no `csv` key** | C01, C02, C03 | IMPLEMENTED (measured) |
| Every CSV hash verifies **for the 7 tracked bar CSVs on this `core.autocrlf=true` checkout** | C03: seven `True`, three `None`; C01 `autocrlf true`, `i/lf w/crlf` | IMPLEMENTED (measured), **checkout-scoped** |
| `BTCUSDT_BINANCE_5m_bars.csv` is gitignored and LF, and its manifest matches the LF bytes | C01 (`.gitignore:46`), C11 (`21396909…`) | IMPLEMENTED (measured) |
| `data/*_bars.csv` also matches the Binance file; forcing CRLF would break it | C11: `wide_matches_binance True`, `would_break_if_forced_crlf True` | IMPLEMENTED (measured) |
| No `.gitattributes` exists | C01 (`attr/` empty) | IMPLEMENTED |
| `data/*_bars.csv text eol=crlf` reproduces every tracked manifest from the HEAD blob | C10: seven `match=True`, `all_match True` | IMPLEMENTED (measured) |
| `data/*USDT_[0-9]*m_bars.csv` matches exactly the 7 tracked bar CSVs and excludes the Binance file | C33: `tracked_not_matching []`, `ondisk_not_matching ['data\\BTCUSDT_BINANCE_5m_bars.csv']`, `binance_matches False` | IMPLEMENTED (measured) |
| No manifest holds `null` for any legacy field; four lack `raw_sha256`; three lack all six | C30 | IMPLEMENTED (measured) |
| `12345678901.0` at DP 18: `quantize` raises `InvalidOperation` at the default `prec = 28` and succeeds in the sized local context (`prec = 30`) | C31 | IMPLEMENTED (measured) |
| Only `bars.py`, `operate.py`, `test_bars.py` mention `verify_manifest` repo-wide | C13 | IMPLEMENTED (measured) |
| B1 quotes 13,999; manifest has 14,008 | [B1_TREND.md:38](../../docs/04-strategies/B1_TREND.md#L38), C07 | IMPLEMENTED |
| 121 ledger rows, 0 pinned, 8 distinct legacy pairs | C09 | IMPLEMENTED (measured) |
| The 230-byte ISO CSV hashes to `428e666a…` and its identity is `7a317e94…` | C24, C25 | IMPLEMENTED (measured) |
| The 216-byte epoch-ms CSV hashes to `70c3f9c1…` and its identity is `21aec7c7…` | C18, C21 | IMPLEMENTED (measured) |
| A second content hash is unnecessary | §2 | PROPOSED |
| `raw_pages_sha256` composite is the page identity | §3b, §4b, C20 | PROPOSED |
| Transform contract of §2a | C17 | PROPOSED |
| NaN/Infinity rejected by the `isinstance(exponent,int)` guard; `-0` normalised | C14, C15 | PROPOSED |
| Quantisation runs in a local context sized `max(28, digits_before_point + DP + 1)`; `rounding` never load-bearing | C31, C32 | PROPOSED |
| Legacy fields are type-checked only — no format check on any of the six | C30 | PROPOSED |
| Writers change for new fetches only; existing files untouched | §1, §7 | PROPOSED |
| `.gitattributes` single-line rule | §5c | PROPOSED |
| T-I9 verdict vocabulary | §5d | PROPOSED |

---

## Commands run, with exact output

Every command below is pasted with its exact output. Commands marked **reads real data (read-only)** touch `data/` or `docs/evidence/`.

**C00 · opening state**

```
$ git --no-pager rev-parse HEAD; git --no-pager status --short
```

```
d227757d5a99bab67211b5ff471c239be7e48579
 M docs/03-methodology/PROFESSIONAL_SOP_MAPPING.md
 M docs/06-plans/cards/INTEGRATION_BATCHES.md
 M docs/evidence/CHECK_C-1.md
 M docs/evidence/REWORK3_GRID_PARITY.md
?? docs/06-plans/cards/M-DATA-01A_PROMPT.md
?? docs/06-plans/cards/M-DATA-01_PROMPT.md
?? docs/evidence/CHECK_M-DATA-01.md
```

**C01 · tracked bar CSVs, EOL attributes, gitignore, autocrlf**

```
git --no-pager ls-files "data/*_bars.csv"; "---"; git --no-pager ls-files --eol "data/*_bars.csv"; "---"; git --no-pager check-ignore -v "data/BTCUSDT_BINANCE_5m_bars.csv"; "---"; git --no-pager config --get core.autocrlf
```

```
data/BTCUSDT_15m_bars.csv
data/BTCUSDT_240m_bars.csv
data/BTCUSDT_60m_bars.csv
data/ETHUSDT_240m_bars.csv
data/ETHUSDT_60m_bars.csv
data/SOLUSDT_240m_bars.csv
data/SOLUSDT_60m_bars.csv
---
i/lf    w/crlf  attr/                 	data/BTCUSDT_15m_bars.csv
i/lf    w/crlf  attr/                 	data/BTCUSDT_240m_bars.csv
i/lf    w/crlf  attr/                 	data/BTCUSDT_60m_bars.csv
i/lf    w/crlf  attr/                 	data/ETHUSDT_240m_bars.csv
i/lf    w/crlf  attr/                 	data/ETHUSDT_60m_bars.csv
i/lf    w/crlf  attr/                 	data/SOLUSDT_240m_bars.csv
i/lf    w/crlf  attr/                 	data/SOLUSDT_60m_bars.csv
---
.gitignore:46:data/BTCUSDT_BINANCE_5m_bars.csv	data/BTCUSDT_BINANCE_5m_bars.csv
---
true
```

**C02 · reads real data (read-only) — funding and bar key sets**

```
& .\.venv\Scripts\python.exe --% -c "import json;print('funding_keys',sorted(json.load(open('data/BTCUSDT_funding_manifest.json')).keys()));print('bar_keys',sorted(json.load(open('data/BTCUSDT_240m_manifest.json')).keys()))"
```

```
funding_keys ['csv_sha256', 'first_funding_utc', 'last_funding_utc', 'raw_pages', 'rows', 'source', 'symbol']
bar_keys ['csv', 'csv_sha256', 'fetched_utc', 'first_bar_utc', 'interval', 'last_bar_utc', 'note', 'raw_pages', 'raw_sha256', 'rows', 'source', 'symbol']
```

**C03 · reads real data (read-only) — all 11 manifests**

```
& .\.venv\Scripts\python.exe --% -c "import glob,json,hashlib,pathlib,os;f=lambda m:(lambda d:(os.path.basename(m),d.get('rows'),str(d.get('csv_sha256'))[:12],d.get('csv'),None if not d.get('csv') else hashlib.sha256((pathlib.Path('data')/d['csv']).read_bytes()).hexdigest()==d.get('csv_sha256')))(json.load(open(m)));[print(*f(m)) for m in sorted(glob.glob('data/*_manifest.json'))]"
```

```
BTCUSDT_15m_manifest.json 38999 6a713ef45f68 BTCUSDT_15m_bars.csv True
BTCUSDT_240m_manifest.json 14008 85bf3403abad BTCUSDT_240m_bars.csv True
BTCUSDT_60m_manifest.json 52999 3ec74e557a81 BTCUSDT_60m_bars.csv True
BTCUSDT_BINANCE_5m_manifest.json None 21396909801b BTCUSDT_BINANCE_5m_bars.csv True
BTCUSDT_funding_manifest.json 6800 74ec013c061e None None
ETHUSDT_240m_manifest.json 12524 40409ee3ba46 ETHUSDT_240m_bars.csv True
ETHUSDT_60m_manifest.json 50096 64c526ffa1bb ETHUSDT_60m_bars.csv True
ETHUSDT_funding_manifest.json 6697 cddcd177f738 None None
SOLUSDT_240m_manifest.json 11240 6f5b37e28126 SOLUSDT_240m_bars.csv True
SOLUSDT_60m_manifest.json 44960 fe172ed6969b SOLUSDT_60m_bars.csv True
SOLUSDT_funding_manifest.json 6304 55fd30509a5e None None
```

**C04 · reads real data (read-only) — 240m bytes and hash**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib,json;b=open('data/BTCUSDT_240m_bars.csv','rb').read();print('bytes',len(b),'crlf',b.count(b'\r\n'),'lf_only',b.count(b'\n')-b.count(b'\r\n'));print('sha256',hashlib.sha256(b).hexdigest());print('manifest',json.load(open('data/BTCUSDT_240m_manifest.json'))['csv_sha256'])"
```

```
bytes 1056515 crlf 14009 lf_only 0
sha256 85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26
manifest 85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26
```

**C05 · reads real data (read-only) — 240m format and decimal places**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib,json;sub=open('data/BTCUSDT_240m_bars.csv','rb').read();lines=sub.split(b'\r\n')[:-1];print('rows',len(lines)-1);print('hdr',lines[0].decode());print('first',lines[1].decode());print('last',lines[-1].decode());print('dp_per_col',[max(len(c.split(b'.')[1]) if b'.' in c else 0 for c in (l.split(b',')[i] for l in lines[1:])) for i in [1,2,3,4,5,6]])"
```

```
rows 14008
hdr bar_open_utc,open,high,low,close,volume,turnover
first 2020-07-12T04:00:00Z,9267,9279,9241,9249.5,405.644,3752004.178
last 2026-12-02T16:00:00Z,59675.1,60183.7,59309.8,59778,12885.105,768240909.3904
dp_per_col [1, 1, 1, 1, 3, 4]
```

**C06 · reads real data (read-only) — canonical 240m digest**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;from decimal import Decimal;DP=8;s=Decimal(1).scaleb(-DP);rows=[l.split(',') for l in open('data/BTCUSDT_240m_bars.csv').read().splitlines()[1:]];out=['bar_open_utc,open,high,low,close,volume,turnover']+[','.join([r[0]]+[format(Decimal(x).quantize(s),'f') for x in r[1:]]) for r in rows];b=('\n'.join(out)+'\n').encode();print('rows',len(rows),'canonical_bytes',len(b),'canonical_sha256',hashlib.sha256(b).hexdigest())"
```

```
rows 14008 canonical_bytes 1610830 canonical_sha256 0524fe8aa81d8ec1f97f17ed97d28aa66ea46f41a2b6de383d370db01f92801a
```

**C07 · reads real data (read-only) — T-I9 old vs current**

```
& .\.venv\Scripts\python.exe --% -c "import json,subprocess;old=json.loads(subprocess.run(['git','show','3eb18a7:data/BTCUSDT_240m_manifest.json'],capture_output=True,text=True).stdout);cur=json.load(open('data/BTCUSDT_240m_manifest.json'));print('old_rows',old['rows'],'cur_rows',cur['rows'],'drift',cur['rows']-old['rows']);print('old_csv_sha256',old['csv_sha256']);print('cur_csv_sha256',cur['csv_sha256']);print('old_raw_pages',old['raw_pages'],'cur_raw_pages',cur['raw_pages'])"
```

```
old_rows 13999 cur_rows 14008 drift 9
old_csv_sha256 a7141e8aff927efd6dca9e088157770bfa803162f2523f84fd0f95dd93da0d83
cur_csv_sha256 85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26
old_raw_pages 14 cur_raw_pages 15
```

**C08 · boundary-blind split demo**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();p1=b'[[\"1767226500000\",\"1.5\",\"2.0\",\"0.5\",\"1.5\",\"20\",\"20\"]]';p2=b'[[\"1767225600000\",\"1.0\",\"2.0\",\"0.50\",\"1.5\",\"10\",\"10\"]]';X=p1+p2;A=X[:100];B=X[100:];comp=lambda hs:h(('['+','.join('\"'+x+'\"' for x in hs)+']').encode());print('concatsha_two_pages',h(p1+p2));print('concatsha_split_at_100',h(A+B));print('concat_blind',h(p1+p2)==h(A+B));print('composite_two_pages',comp([h(p1),h(p2)]));print('composite_split_at_100',comp([h(A),h(B)]));print('composite_sees_boundary',comp([h(p1),h(p2)])!=comp([h(A),h(B)]));print('composite_reversed',comp([h(p2),h(p1)]))"
```

```
concatsha_two_pages ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2
concatsha_split_at_100 ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2
concat_blind True
composite_two_pages 636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9
composite_split_at_100 4901dab194018481ec9b07327ef6a1d8bae752266b906cfbb9b927e57a0ef08b
composite_sees_boundary True
composite_reversed 790784eea268ebccb590295610055eeefdae16b297e3972a8762f29dbd36080f
```

**C09 · reads real data (read-only) — ledger census and row 0 identity**

```
& .\.venv\Scripts\python.exe --% -c "import json;rows=[json.loads(l) for l in open('docs/evidence/trials.jsonl') if l.strip()];print('ledger_rows',len(rows));print('with_data_sha256',sum(1 for r in rows if r.get('data_sha256')));print('distinct_legacy_pairs',len({(r['dataset_id'],r['spec_sha256']) for r in rows}));import hashlib;r=rows[0];p=tuple(sorted((str(k),str(v)) for k,v in dict(tuple(tuple(x) for x in r.get('params',[]))).items()));blob=json.dumps({'dataset_id':r['dataset_id'],'rule':r['rule'],'params':[list(x) for x in p],'spec_sha256':r['spec_sha256']},sort_keys=True,separators=(',',':')).encode();print('row0_dataset_id',r['dataset_id']);print('row0_rule',r['rule']);print('row0_legacy_key',hashlib.sha256(blob).hexdigest())"
```

```
ledger_rows 121
with_data_sha256 0
distinct_legacy_pairs 8
row0_dataset_id btcusdt-2025-10-20-2026-11-30-m15
row0_rule hourly_box_sweep
row0_legacy_key 5a21a8aa7bd3547aa38a22e7c6a9d3b62cb8b38a0838225a2c87bdec2025dd57
```

**C10 · seven-blob LF→CRLF comparison**

```
& .\.venv\Scripts\python.exe --% -c "import subprocess,hashlib,json;cl=lambda b:hashlib.sha256(b.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')).hexdigest();g=lambda n:(lambda b,m:(n,hashlib.sha256(b).hexdigest(),cl(b),m['csv_sha256'],cl(b)==m['csv_sha256'],m['rows']))(subprocess.run(['git','show','HEAD:data/'+n+'_bars.csv'],capture_output=True).stdout,json.load(open('data/'+n+'_manifest.json')));names=['BTCUSDT_15m','BTCUSDT_240m','BTCUSDT_60m','ETHUSDT_240m','ETHUSDT_60m','SOLUSDT_240m','SOLUSDT_60m'];res=[g(n) for n in names];[print('%-14s blob=%s crlf=%s manifest=%s match=%s rows=%s'%r) for r in res];print('all_match',all(r[4] for r in res))"
```

```
BTCUSDT_15m    blob=58b1462339e0d131e64358731bb9afa907b6aaa34a6f6f95a4c06a65a3b90caa crlf=6a713ef45f6825b0da1a212212af07c886dd5a8c5ab408250a0aef6a5ac5419d manifest=6a713ef45f6825b0da1a212212af07c886dd5a8c5ab408250a0aef6a5ac5419d match=True rows=38999
BTCUSDT_240m   blob=1999fa9427ac5475e64b81d9d10efa386a36248c66bec337569fd4e165d72791 crlf=85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26 manifest=85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26 match=True rows=14008
BTCUSDT_60m    blob=ccd2cff690ee2793b88100510a3800f7f960bca3167c01a3f6dae732952b7983 crlf=3ec74e557a8155ed875790523fa2190f3ff0c45d49f4ec85a82a31686bbaedba manifest=3ec74e557a8155ed875790523fa2190f3ff0c45d49f4ec85a82a31686bbaedba match=True rows=52999
ETHUSDT_240m   blob=ff0639618780446a749742eff4a06e8a79d8b2d2268b74d146acad4cc3006ddc crlf=40409ee3ba4667dc7c76af848b36151d377d06ce9e0969a615b5ee9fdd40da9b manifest=40409ee3ba4667dc7c76af848b36151d377d06ce9e0969a615b5ee9fdd40da9b match=True rows=12524
ETHUSDT_60m    blob=95872458a0598522ef63071b3687637acff1ce1e8bf84a90543f1cbe00f2c2b8 crlf=64c526ffa1bb271f04ab72ef760e375ce8d14b47e3e589b183093ea01675adab manifest=64c526ffa1bb271f04ab72ef760e375ce8d14b47e3e589b183093ea01675adab match=True rows=50096
SOLUSDT_240m   blob=d568774db8eeab748f9d75cad6362581eec15ce679f669220d50f1f870af91f5 crlf=6f5b37e28126fda490a1baab755ce840598ffbf627938c4e05715907b9ac8e47 manifest=6f5b37e28126fda490a1baab755ce840598ffbf627938c4e05715907b9ac8e47 match=True rows=11240
SOLUSDT_60m    blob=e5f8eb72f89d9f4a92222c1ca8b11d96d4cbeff63d0fd28492845a0f152c969f crlf=fe172ed6969b7fc056a1c9dcc5369e968cf894fd4ab8106ea5df6e9b6c828a76 manifest=fe172ed6969b7fc056a1c9dcc5369e968cf894fd4ab8106ea5df6e9b6c828a76 match=True rows=44960
all_match True
```

**C11 · reads real data (read-only) — wide pattern and Binance break check**

```
& .\.venv\Scripts\python.exe --% -c "import fnmatch,hashlib,json;wide='data/*_bars.csv';print('wide_matches_binance',fnmatch.fnmatch('data/BTCUSDT_BINANCE_5m_bars.csv',wide));b=open('data/BTCUSDT_BINANCE_5m_bars.csv','rb').read();m=json.load(open('data/BTCUSDT_BINANCE_5m_manifest.json'));crlf=b.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n');print('binance_on_disk_sha',hashlib.sha256(b).hexdigest());print('binance_manifest_sha',m['csv_sha256']);print('binance_crlf_sha',hashlib.sha256(crlf).hexdigest());print('would_break_if_forced_crlf',hashlib.sha256(crlf).hexdigest()!=m['csv_sha256'])"
```

```
wide_matches_binance True
binance_on_disk_sha 21396909801b383f0fdcf2078ddce107526ec79523ddbab1728b2690bb4fe34c
binance_manifest_sha 21396909801b383f0fdcf2078ddce107526ec79523ddbab1728b2690bb4fe34c
binance_crlf_sha b4c5d5878a5467ec994b63d3b88ac2c0ed309ec3994d63a6945ac8a123160f64
would_break_if_forced_crlf True
```

**C12 · removed in this revision**

C12 was an attributes probe that wrote a temporary file under `%TEMP%`. It is **removed**: no command in this revision writes any file, temp included. The attribute evidence is C10 (in-memory hash comparison) and C33 (non-writing `fnmatch` check). The temp files created by earlier revisions — `%TEMP%\gitattrs_probe\attributes`, `%TEMP%\gitattrs_probe2\attributes`, `%TEMP%\gitattrs_probe3\attributes` — were created outside the repository and have all been deleted.

**C13 · repo-wide `verify_manifest` search**

```
& .\.venv\Scripts\python.exe --% -c "import glob;hits=sorted(f for f in glob.glob('scripts/*.py')+glob.glob('src/bybit_ai_exec/**/*.py',recursive=True)+glob.glob('tests/*.py') if 'verify_manifest' in open(f,encoding='utf-8').read());print('files_with_verify_manifest',hits);print('fetch_funding_has_it','verify_manifest' in open('scripts/fetch_funding.py').read())"
```

```
files_with_verify_manifest ['src/bybit_ai_exec\\bars.py', 'src/bybit_ai_exec\\operate.py', 'tests\\test_bars.py']
fetch_funding_has_it False
```

**C14 · NaN/Infinity/excess guard**

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal;DP=8;ok=lambda s:isinstance(Decimal(s).as_tuple().exponent,int) and Decimal(s).as_tuple().exponent>=-DP;[print(repr(c),'valid',ok(c)) for c in ['1.0','1.00','1.00000001','1.000000001']];print('nan_exp',Decimal('NaN').as_tuple().exponent);print('inf_exp',Decimal('Infinity').as_tuple().exponent);print('nan_check_int',isinstance(Decimal('NaN').as_tuple().exponent,int));print('inf_check_int',isinstance(Decimal('Infinity').as_tuple().exponent,int))"
```

```
'1.0' valid True
'1.00' valid True
'1.00000001' valid True
'1.000000001' valid False
nan_exp n
inf_exp F
nan_check_int False
inf_check_int False
```

**C15 · negative zero**

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal;DP=8;sc=Decimal(1).scaleb(-DP);print('neg_zero_raw',format(Decimal('-0.0').quantize(sc),'f'));print('neg_zero_norm',format((Decimal('-0.0')+0).quantize(sc),'f'));print('neg_zero_differs',format(Decimal('-0.0').quantize(sc),'f')!=format(Decimal('0.0').quantize(sc),'f'))"
```

```
neg_zero_raw -0.00000000
neg_zero_norm 0.00000000
neg_zero_differs True
```

**C16 · non-numeric rejection**

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal;g={'Decimal':Decimal};exec('try:\n Decimal(chr(97)+chr(98)+chr(99))\nexcept Exception as e:\n t=type(e).__name__',g);print('non_numeric_raises',g['t'])"
```

```
non_numeric_raises InvalidOperation
```

**C17 · transform contract**

```
& .\.venv\Scripts\python.exe --% -c "COLS=['bar_open_utc','open','high','low','close','volume','turnover'];chk=lambda t:([] if list(t)==COLS else ['columns_order'])+(['duplicate_columns'] if len(set(t))!=len(t) else [])+(['bad_types'] if not (isinstance(t,(list,tuple)) and all(isinstance(c,str) for c in t)) else []);dpchk=lambda d:['dp_not_int'] if not all(isinstance(v,int) and not isinstance(v,bool) for v in d.values()) else (['dp_out_of_range'] if not all(0<=v<=18 for v in d.values()) else (['timestamp_column_present'] if 'bar_open_utc' in d else (['dp_unknown_column'] if set(d)-set(COLS) else ['ok'])));good={'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8};print('good',chk(COLS),dpchk(good));print('dup',chk(['bar_open_utc','open','high','low','close','volume','volume']),dpchk(good));print('order',chk(['bar_open_utc','high','open','low','close','volume','turnover']),dpchk(good));print('ts_in_dp',chk(COLS),dpchk({**good,'bar_open_utc':0}));print('dp19',chk(COLS),dpchk({**good,'open':19}));print('dp_float',chk(COLS),dpchk({**good,'open':8.0}));print('dp_str',chk(COLS),dpchk({**good,'open':'8'}));print('extra_col_key',chk(COLS),dpchk({**good,'vwap':4}))"
```

```
good [] ['ok']
dup ['columns_order', 'duplicate_columns'] ['ok']
order ['columns_order'] ['ok']
ts_in_dp [] ['timestamp_column_present']
dp19 [] ['dp_out_of_range']
dp_float [] ['dp_not_int']
dp_str [] ['dp_not_int']
extra_col_key [] ['dp_unknown_column']
```

**C18 · 216-byte epoch-ms CSV from literals**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();csv=b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000\r\n1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000\r\n';print('bytes',len(csv));print('sha256',h(csv));print('crlf',csv.count(b'\r\n'));print(repr(csv))"
```

```
bytes 216
sha256 70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5
crlf 3
b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000\r\n1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000\r\n'
```

**C19 · printed manifest and recomputation**

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,json;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();csv=b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000\r\n1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000\r\n';T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};M={'identity_schema':'dataset-identity/1','symbol':'BTCUSDT','interval':'15','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','rows':2,'first_bar_utc':'1767225900000','last_bar_utc':'1767226500000','csv':'SYNTH_BTCUSDT_15m_bars.csv','csv_sha256':h(csv),'raw_pages':2,'raw_sha256':'ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2','raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','parser_name':'fetch_bars.write_csv','parser_version':'1','transform':T,'fetched_utc':'2026-12-01T00:00:00Z','note':'synthetic fixture','dataset_identity':'21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6'};print(json.dumps(M,indent=2));b=json.loads(json.dumps(M,indent=2));P={'schema':b['identity_schema'],'content_sha256':b['csv_sha256'],'raw_pages':b['raw_pages'],'raw_pages_sha256':b['raw_pages_sha256'],'source':b['source'],'source_id':b['source_id'],'venue':b['venue'],'market_category':b['market_category'],'symbol':b['symbol'],'interval':b['interval'],'parser':{'name':b['parser_name'],'version':b['parser_version']},'transform':b['transform']};print('csv_bytes',len(csv),'csv_sha256',M['csv_sha256']);print('recomputed',h(canonical(P)));print('matches',h(canonical(P))==b['dataset_identity']);print('payload_bytes',len(canonical(P)))"
```

```
{
  "identity_schema": "dataset-identity/1",
  "symbol": "BTCUSDT",
  "interval": "15",
  "source": "https://api.bybit.com/v5/market/kline",
  "source_id": "bybit-v5-kline",
  "venue": "bybit",
  "market_category": "linear",
  "rows": 2,
  "first_bar_utc": "1767225900000",
  "last_bar_utc": "1767226500000",
  "csv": "SYNTH_BTCUSDT_15m_bars.csv",
  "csv_sha256": "70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5",
  "raw_pages": 2,
  "raw_sha256": "ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2",
  "raw_pages_sha256": "636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9",
  "parser_name": "fetch_bars.write_csv",
  "parser_version": "1",
  "transform": {
    "columns": [
      "bar_open_utc",
      "open",
      "high",
      "low",
      "close",
      "volume",
      "turnover"
    ],
    "decimal_places": {
      "open": 8,
      "high": 8,
      "low": 8,
      "close": 8,
      "volume": 8,
      "turnover": 8
    },
    "drop_unclosed_final_bar": true
  },
  "fetched_utc": "2026-12-01T00:00:00Z",
  "note": "synthetic fixture",
  "dataset_identity": "21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6"
}
csv_bytes 216 csv_sha256 70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5
recomputed 21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6
matches True
payload_bytes 625
```

**C20 · page hashes and both raw composites**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();p1=b'[[\"1767226500000\",\"1.5\",\"2.0\",\"0.5\",\"1.5\",\"20\",\"20\"]]';p2=b'[[\"1767225600000\",\"1.0\",\"2.0\",\"0.50\",\"1.5\",\"10\",\"10\"]]';print('p1_bytes',len(p1),'p1_sha256',h(p1));print('p2_bytes',len(p2),'p2_sha256',h(p2));print('raw_sha256',h(p1+p2));print('raw_pages_sha256',h((lambda hs:('['+','.join('\"'+x+'\"' for x in hs)+']').encode())([h(p1),h(p2)])))"
```

```
p1_bytes 53 p1_sha256 f42e9206511eb7dbb2abb261f786cccbb38de297c519a851cce959d240f9a207
p2_bytes 54 p2_sha256 ad29599d198136267ce8afcb608ff1516ff5f34367c78a6f72a439f99788bbd6
raw_sha256 ccd2de6ef62c935908540c7120c9aed2e6efd51acf7a3e7316eaab6ca3721ef2
raw_pages_sha256 636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9
```

**C21 · payload and identity for the 216-byte example**

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,json;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};P={'schema':'dataset-identity/1','content_sha256':'70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5','raw_pages':2,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','symbol':'BTCUSDT','interval':'15','parser':{'name':'fetch_bars.write_csv','version':'1'},'transform':T};print('payload_json',canonical(P).decode());print('payload_bytes',len(canonical(P)));print('dataset_identity',h(canonical(P)))"
```

```
payload_json {"content_sha256":"70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5","interval":"15","market_category":"linear","parser":{"name":"fetch_bars.write_csv","version":"1"},"raw_pages":2,"raw_pages_sha256":"636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9","schema":"dataset-identity/1","source":"https://api.bybit.com/v5/market/kline","source_id":"bybit-v5-kline","symbol":"BTCUSDT","transform":{"columns":["bar_open_utc","open","high","low","close","volume","turnover"],"decimal_places":{"close":8,"high":8,"low":8,"open":8,"turnover":8,"volume":8},"drop_unclosed_final_bar":true},"venue":"bybit"}
payload_bytes 625
dataset_identity 21aec7c7b6333db7777ffd55c9e10578e2edd22a142127ceabcd5b24a74488b6
```

**C22 · transform canonical bytes and digest**

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,json;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};print('transform_json',canonical(T).decode());print('transform_sha256',h(canonical(T)));print('transform_bytes',len(canonical(T)))"
```

```
transform_json {"columns":["bar_open_utc","open","high","low","close","volume","turnover"],"decimal_places":{"close":8,"high":8,"low":8,"open":8,"turnover":8,"volume":8},"drop_unclosed_final_bar":true}
transform_sha256 01bbfdaaab81961de958f106e6f121746c003ce6209faf5aa33a2829b24da469
transform_bytes 186
```

**C23b · sensitivity, 15 mutations**

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda p:hashlib.sha256(canonical(p)).hexdigest();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};b={'schema':'dataset-identity/1','content_sha256':'428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda','raw_pages':2,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','symbol':'BTCUSDT','interval':'15','parser':{'name':'fetch_bars.write_csv','version':'1'},'transform':T};base=h(b);muts=[('schema',{**b,'schema':'dataset-identity/2'}),('content_sha256',{**b,'content_sha256':'428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fdb'}),('raw_pages',{**b,'raw_pages':3}),('raw_pages_sha256',{**b,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d8'}),('source',{**b,'source':'https://example.invalid/kline'}),('source_id',{**b,'source_id':'binance-v3-klines'}),('venue',{**b,'venue':'binance'}),('market_category',{**b,'market_category':'spot'}),('symbol',{**b,'symbol':'ETHUSDT'}),('interval',{**b,'interval':'60'}),('parser.name',{**b,'parser':{'name':'refresh_bars.write_csv','version':'1'}}),('parser.version',{**b,'parser':{'name':'fetch_bars.write_csv','version':'2'}}),('transform.decimal_places',{**b,'transform':{**T,'decimal_places':{**T['decimal_places'],'open':6}}}),('transform.drop_unclosed_final_bar',{**b,'transform':{**T,'drop_unclosed_final_bar':False}}),('transform.columns',{**b,'transform':{**T,'columns':['bar_open_utc','open','high','low','close','volume']}})];print('base',base);[print(k.ljust(34),'SAME' if h(p)==base else 'differs',h(p)[:16]) for k,p in muts]"
```

```
base 7a317e94672b7101a5c25d4ceb488de9eec7bcbbed4795f6b89d23265f08d9f7
schema                             differs fa52148097c73eec
content_sha256                     differs 9bcfbf049c9696e3
raw_pages                          differs c6a37f357b9a9639
raw_pages_sha256                   differs 773b07efbc1bed43
source                             differs 425b78e81893bcdf
source_id                          differs ff9d42cac61cc3c0
venue                              differs 78b709329e3e25e6
market_category                    differs 166429cc91025ea6
symbol                             differs 0131573ee736eab4
interval                           differs 74f9a248085040a7
parser.name                        differs c37b6c900b491393
parser.version                     differs 92e9df09c67c157a
transform.decimal_places           differs 07b4e449b67a9f03
transform.drop_unclosed_final_bar  differs 420905afa668282a
transform.columns                  differs f91174b3c4bce217
```

**C24 · 230-byte ISO CSV via `csv.writer` plus identity**

```
& .\.venv\Scripts\python.exe --% -c "import sys,hashlib,csv,io;sys.path.insert(0,'src');from bybit_ai_exec.spec import canonical;h=lambda b:hashlib.sha256(b).hexdigest();buf=io.StringIO();w=csv.writer(buf);w.writerow(['bar_open_utc','open','high','low','close','volume','turnover']);w.writerow(['2026-01-01T00:05:00Z','1.00000000','2.00000000','0.50000000','1.50000000','10.00000000','10.00000000']);w.writerow(['2026-01-01T00:15:00Z','1.50000000','2.00000000','0.50000000','1.50000000','20.00000000','20.00000000']);cb=buf.getvalue().encode();T={'columns':['bar_open_utc','open','high','low','close','volume','turnover'],'decimal_places':{'open':8,'high':8,'low':8,'close':8,'volume':8,'turnover':8},'drop_unclosed_final_bar':True};P={'schema':'dataset-identity/1','content_sha256':h(cb),'raw_pages':2,'raw_pages_sha256':'636eae2de57f7f7bfd15d584d7f34d7901da97645ff560a83a69886ea41147d9','source':'https://api.bybit.com/v5/market/kline','source_id':'bybit-v5-kline','venue':'bybit','market_category':'linear','symbol':'BTCUSDT','interval':'15','parser':{'name':'fetch_bars.write_csv','version':'1'},'transform':T};print('csv_bytes',len(cb),'crlf',cb.count(b'\r\n'));print('csv_sha256',h(cb));print('payload_bytes',len(canonical(P)));print('dataset_identity',h(canonical(P)))"
```

```
csv_bytes 230 crlf 3
csv_sha256 428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda
payload_bytes 625
dataset_identity 7a317e94672b7101a5c25d4ceb488de9eec7bcbbed4795f6b89d23265f08d9f7
```

**C25 · six CSV variants, including the wrong-stamp control**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();H='bar_open_utc,open,high,low,close,volume,turnover';R=['2026-01-01T00:05:00Z,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000','2026-01-01T00:15:00Z,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];S=['2026-01-01T00:05:00Z,1.0,2.0,0.50,1.5,10,10','2026-01-01T00:15:00Z,1.5,2.0,0.5,1.5,20,20'];R3=R+['2026-01-01T00:30:00Z,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];E=['1767225900000,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000','1767226500000,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];Z=['2026-01-01T00:00:00Z,1.00000000,2.00000000,0.50000000,1.50000000,10.00000000,10.00000000','2026-01-01T00:15:00Z,1.50000000,2.00000000,0.50000000,1.50000000,20.00000000,20.00000000'];mk=lambda rows,sep:(H+sep+sep.join(rows)+sep).encode();V={'iso_2row_fixed':mk(R,'\r\n'),'iso_2row_sparse':mk(S,'\r\n'),'iso_2row_lf':mk(R,'\n'),'iso_3row_fixed':mk(R3,'\r\n'),'epoch_2row_fixed':mk(E,'\r\n'),'iso_2row_wrong_stamp':mk(Z,'\r\n')};[print(k.ljust(20),len(v),h(v)) for k,v in V.items()];print('any_428e666a',any(h(v).startswith('428e666a') for v in V.values()))"
```

```
iso_2row_fixed       230 428e666a151ae4c46f5cee83247ac16f436b6068d87b8d3cb2662fd9f6121fda
iso_2row_sparse      139 ee30baa179388c8bdafcbc85b208302e137371be7a0818a94cd1922334ef2596
iso_2row_lf          227 234ea3c6f95af3634e238b77d4df56c930fbcca084b0b1caf88ab17baff60686
iso_3row_fixed       320 4374ce670dfffb521072904b70b22ae38a2718751a250cfce857fb68058f9017
epoch_2row_fixed     216 70c3f9c11c4282366225f156c5692e5597222812119254e2d6ff3a7cec2a10e5
iso_2row_wrong_stamp 230 6eec95e0ecf6898e9c3201af1576d39bf04bd1e19d143be67dbbe6809fb75546
any_428e666a True
```

**C26 · reads real data (read-only) — every manifest key each writer echoes**

```
& .\.venv\Scripts\python.exe --% -c "import re;files=['scripts/fetch_bars.py','scripts/refresh_bars.py','scripts/fetch_funding.py','scripts/build_m5_from_binance.py'];pat=re.compile(r'manifest\[.([a-z_0-9]+).\]');[print(f,sorted(set(pat.findall(open(f).read())))) for f in files]"
```

```
scripts/fetch_bars.py ['csv_sha256', 'first_bar_utc', 'last_bar_utc', 'rows']
scripts/refresh_bars.py ['csv_sha256', 'first_bar_utc', 'last_bar_utc', 'rows']
scripts/fetch_funding.py ['csv_sha256', 'first_funding_utc', 'last_funding_utc', 'rows']
scripts/build_m5_from_binance.py ['first_bar_utc', 'last_bar_utc', 'timestamp_units']
```

**C27 · stamp-length arithmetic**

```
& .\.venv\Scripts\python.exe --% -c "print('epoch_stamp_len',len('1767225900000'));print('iso_stamp_len',len('2026-01-01T00:05:00Z'));print('delta_per_row',len('2026-01-01T00:05:00Z')-len('1767225900000'));print('216_plus_2_rows',216+2*(len('2026-01-01T00:05:00Z')-len('1767225900000')))"
```

```
epoch_stamp_len 13
iso_stamp_len 20
delta_per_row 7
216_plus_2_rows 230
```

**C28 · sparse 125-byte variant (counter-example)**

```
& .\.venv\Scripts\python.exe --% -c "import hashlib;h=lambda b:hashlib.sha256(b).hexdigest();hdr='bar_open_utc,open,high,low,close,volume,turnover';r1='1767225900000,1.0,2.0,0.50,1.5,10,10';r2='1767226500000,1.5,2.0,0.5,1.5,20,20';csv=(hdr+'\r\n'+r1+'\r\n'+r2+'\r\n').encode();print('bytes',len(csv));print('sha256',h(csv));print('crlf',csv.count(b'\r\n'));print(repr(csv))"
```

```
bytes 125
sha256 70019c4628a003f2c5765faf53b13b6650cb66d140cd6301593029b53588bfc6
crlf 3
b'bar_open_utc,open,high,low,close,volume,turnover\r\n1767225900000,1.0,2.0,0.50,1.5,10,10\r\n1767226500000,1.5,2.0,0.5,1.5,20,20\r\n'
```

**C28b · epoch-ms to ISO conversion**

```
& .\.venv\Scripts\python.exe --% -c "import datetime as d;print('1767225600000 ->',d.datetime.fromtimestamp(1767225600000/1000,d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'));print('1767225900000 ->',d.datetime.fromtimestamp(1767225900000/1000,d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'));print('1767226500000 ->',d.datetime.fromtimestamp(1767226500000/1000,d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))"
```

```
1767225600000 -> 2026-01-01T00:00:00Z
1767225900000 -> 2026-01-01T00:05:00Z
1767226500000 -> 2026-01-01T00:15:00Z
```

**C29 · closing state**

```
$ git --no-pager rev-parse HEAD; git --no-pager status --short
```

```
d227757d5a99bab67211b5ff471c239be7e48579
 M docs/03-methodology/PROFESSIONAL_SOP_MAPPING.md
 M docs/06-plans/cards/INTEGRATION_BATCHES.md
 M docs/evidence/CHECK_C-1.md
 M docs/evidence/REWORK3_GRID_PARITY.md
?? docs/06-plans/cards/M-DATA-01A_PROMPT.md
?? docs/06-plans/cards/M-DATA-01_PROMPT.md
?? docs/evidence/CHECK_M-DATA-01.md
```

**C30 · reads real data (read-only) — legacy-field census across all 11 manifests**

```
& .\.venv\Scripts\python.exe --% -c "import glob,json,os;F=['first_bar_utc','last_bar_utc','csv','fetched_utc','note','raw_sha256'];[print(os.path.basename(m).ljust(34),{k:('absent' if k not in (d:=json.load(open(m))) else ('null' if d[k] is None else 'str')) for k in F}) for m in sorted(glob.glob('data/*_manifest.json'))]"
```

```
BTCUSDT_15m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
BTCUSDT_240m_manifest.json         {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
BTCUSDT_60m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
BTCUSDT_BINANCE_5m_manifest.json   {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
BTCUSDT_funding_manifest.json      {'first_bar_utc': 'absent', 'last_bar_utc': 'absent', 'csv': 'absent', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
ETHUSDT_240m_manifest.json         {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
ETHUSDT_60m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
ETHUSDT_funding_manifest.json      {'first_bar_utc': 'absent', 'last_bar_utc': 'absent', 'csv': 'absent', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
SOLUSDT_240m_manifest.json         {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
SOLUSDT_60m_manifest.json          {'first_bar_utc': 'str', 'last_bar_utc': 'str', 'csv': 'str', 'fetched_utc': 'str', 'note': 'str', 'raw_sha256': 'str'}
SOLUSDT_funding_manifest.json      {'first_bar_utc': 'absent', 'last_bar_utc': 'absent', 'csv': 'absent', 'fetched_utc': 'absent', 'note': 'absent', 'raw_sha256': 'absent'}
```

**C31 · `quantize` at the default precision 28 and in the sized local context**

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal,localcontext,getcontext;DP=18;s='12345678901.0';d=Decimal(s);t=d.as_tuple();db=len(t.digits)+t.exponent;prec=max(28,db+DP+1);q=Decimal(1).scaleb(-DP);g={'Decimal':Decimal,'localcontext':localcontext,'d':d,'q':q,'DP':DP,'prec':prec,'format':format};exec('try:\n r0=format(d.quantize(q),chr(102))\nexcept Exception as e:\n r0=type(e).__name__\nwith localcontext() as ctx:\n ctx.prec=prec\n r1=format(d.quantize(q),chr(102))',g);print('value',s,'digits_before_point',db,'DP',DP,'prec',prec,'default_prec',getcontext().prec);print('default_prec28',g['r0']);print('sized_context',g['r1'])"
```

```
value 12345678901.0 digits_before_point 11 DP 18 prec 30 default_prec 28
default_prec28 InvalidOperation
sized_context 12345678901.000000000000000000
```

**C32 · `12345678901.0` at DP 18 under the sized local context, with place count**

```
& .\.venv\Scripts\python.exe --% -c "from decimal import Decimal,localcontext,getcontext;DP=18;s='12345678901.0';d=Decimal(s);t=d.as_tuple();db=len(t.digits)+t.exponent;prec=max(28,db+DP+1);g={'Decimal':Decimal,'localcontext':localcontext,'d':d,'DP':DP,'prec':prec,'format':format};exec('with localcontext() as ctx:\n ctx.prec=prec\n r=format(d.quantize(Decimal(1).scaleb(-DP)),chr(102))',g);print('value',s,'digits_before_point',db,'DP',DP,'prec',prec,'default_prec',getcontext().prec);print('rendered',g['r']);print('places',len(g['r'].split('.')[1]))"
```

```
value 12345678901.0 digits_before_point 11 DP 18 prec 30 default_prec 28
rendered 12345678901.000000000000000000
places 18
```

**C33 · non-writing `fnmatch` check of the narrowed attribute pattern**

```
& .\.venv\Scripts\python.exe --% -c "import fnmatch,glob,subprocess;pat='data/*USDT_[0-9]*m_bars.csv';tracked=subprocess.run(['git','ls-files','data/*_bars.csv'],capture_output=True,text=True).stdout.split();ondisk=sorted(glob.glob('data/*_bars.csv'));print('pattern',pat);print('tracked_matching',[f for f in tracked if fnmatch.fnmatch(f,pat)]);print('tracked_not_matching',[f for f in tracked if not fnmatch.fnmatch(f,pat)]);print('ondisk_matching',[f for f in ondisk if fnmatch.fnmatch(f,pat)]);print('ondisk_not_matching',[f for f in ondisk if not fnmatch.fnmatch(f,pat)]);print('binance_matches',fnmatch.fnmatch('data/BTCUSDT_BINANCE_5m_bars.csv',pat))"
```

```
pattern data/*USDT_[0-9]*m_bars.csv
tracked_matching ['data/BTCUSDT_15m_bars.csv', 'data/BTCUSDT_240m_bars.csv', 'data/BTCUSDT_60m_bars.csv', 'data/ETHUSDT_240m_bars.csv', 'data/ETHUSDT_60m_bars.csv', 'data/SOLUSDT_240m_bars.csv', 'data/SOLUSDT_60m_bars.csv']
tracked_not_matching []
ondisk_matching ['data\\BTCUSDT_15m_bars.csv', 'data\\BTCUSDT_240m_bars.csv', 'data\\BTCUSDT_60m_bars.csv', 'data\\ETHUSDT_240m_bars.csv', 'data\\ETHUSDT_60m_bars.csv', 'data\\SOLUSDT_240m_bars.csv', 'data\\SOLUSDT_60m_bars.csv']
ondisk_not_matching ['data\\BTCUSDT_BINANCE_5m_bars.csv']
binance_matches False
```

**C34 · closing state, re-checked after the edits**

```
$ git --no-pager rev-parse HEAD; git --no-pager status --short
```

```
d227757d5a99bab67211b5ff471c239be7e48579
 M docs/03-methodology/PROFESSIONAL_SOP_MAPPING.md
 M docs/06-plans/cards/INTEGRATION_BATCHES.md
 M docs/evidence/CHECK_C-1.md
 M docs/evidence/REWORK3_GRID_PARITY.md
?? docs/06-plans/cards/M-DATA-01A_PROMPT.md
?? docs/06-plans/cards/M-DATA-01_PROMPT.md
?? docs/evidence/CHECK_M-DATA-01.md
```

---

## Failed commands, with their errors

**The exact text and output of the failed attempts were not retained.** The commands below were run in earlier turns of this session; their verbatim command lines and verbatim error text were not captured at the time, and I will not reconstruct them. What follows is one line per failure saying what it tried, and confirming that no reported result depends on it.

| # | What it tried | Status |
|---|---|---|
| F1 | A `python -c` invocation whose body contained inner double quotes, run without the `--%` stop-parsing token, so PowerShell consumed the quotes before Python saw them. | Superseded. Every command in this report uses `--%`; no result depends on F1. |
| F2 | A `;`-joined pair of `python -c` invocations, same quoting problem. | Superseded. No result depends on F2. |
| F3 | A mutation probe with a malformed list comprehension (unclosed bracket). | Superseded. The reported mutation table is C23b, which ran successfully. |
| F4 | A column-count probe that indexed past the end of a short row. | Superseded. Column counts are reported from C05, which ran successfully. |
| F5 | A rename probe that wrongly included `csv` in the identity payload, so it printed the opposite of the intended result. | Superseded. The rename rule is stated in §3b and exercised by T4; no reported digest depends on F5. |
| F6 | A multi-line `def` inside `python -c`, which PowerShell cannot parse. | Superseded. Every command in this report is a single line or uses `exec` with an escaped newline. |
| F7 | A multi-line `for` loop inside `python -c`. | Superseded. Loops are written as lambda chains or list comprehensions. |
| F8 | The seven-blob comparison written as a multi-line `for`. | Superseded by C10, which ran successfully and is the evidence for the rule. |
| F9 | The manifest inventory written with `def`/`if`. | Superseded by C03 and C30, which ran successfully. |
| F10 | An `exec` call passing a separate namespace dict that was never defined. | Superseded. C16 and C32 pass one globals dict and ran successfully. |
| F11 | A decimal-places probe written as a multi-line `for f in files`. | Superseded. Decimal places are reported from C05, which ran successfully. |
| F12 | A probe passing a `bytes` object to `canonical()`, which is not JSON-serialisable. | Superseded. C19 and C21 pass manifest-shaped dicts and ran successfully. |
| F13 | An attributes probe using `Set-Content -NoNewline`, where the backtick-`n` was not interpreted so two rules became one line. | Superseded. No attribute probe is run in this revision; the evidence is C10 and C33. |
| F14 | A sensitivity probe with a typo (`mix` for `muts`). | Superseded by C23b, which ran successfully and is the reported table. |
| F15 | Two placeholder invocations with an empty Python body. | No output, no effect. No result depends on F15. |
| F16 | The first ISO example, built with `2026-01-01T00:00:00Z` for the row whose epoch-ms stamp is `1767225900000` (which is `2026-01-01T00:05:00Z`). | Superseded by C24/C25/C28b, which ran successfully. The corrected digest `428e666a…` is the one reported. |
| F17 | An attributes probe that wrote a temporary file under `%TEMP%`. | Superseded. No command in this revision writes any file; the temp files were created outside the repository and have all been deleted. |

**Every result in this report comes from a successful command printed with its own output.** No digest, count, byte length or measurement in §1–§8 is taken from a failed attempt. The failed attempts above are listed only so the record is complete; none of them is cited as evidence anywhere in the report.

READY FOR CHECK

This is not a PASS.
