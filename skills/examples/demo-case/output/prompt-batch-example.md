# Translation request — segments P001..P005

Translate the source segments below into zh.

## Hard rules

1. Return exactly one JSON object per segment, one per line, no prose around them.
2. Keep every ⟦Sxx⟧ placeholder verbatim and in place. Do not translate, renumber, move or drop one.
3. Use the locked glossary exactly. A different rendering of a locked term is a defect.
4. Do not add facts, numbers, citations or cross-references that are absent from the source.
5. Preserve paragraph boundaries: one output object per input segment, same id.
6. If a phrase cannot be translated with confidence, translate it and add a note starting with `UNCERTAIN:`.
7. Do not merge, split or reorder segments, even when a sentence continues across a boundary.

## Output shape

```jsonl
{"id": "P001", "target": "译文……", "notes": ""}
```

## Locked glossary for this batch

| source | target |
|---|---|
| abstract | 摘要 |
| equation | 公式 |
| microstructure | 微观结构 |
| specific surface area | 比表面积 |
| phase | 相 |
| diffraction peak | 衍射峰 |
| thin film | 薄膜 |
| substrate | 基底 |
| annealing | 退火 |
| X-ray diffraction | X 射线衍射 |
| band gap | 带隙 |

## Source segments

### P001 · heading

# Effect of Annealing Temperature on the Microstructure of TiO2 Thin Films

### P002 · heading

## Abstract

### P003 · para

Titanium dioxide (TiO2) thin films were deposited on fused silica substrates by magnetron sputtering and annealed at ⟦S11⟧–⟦S04⟧ in air ⟦S01⟧. X-ray diffraction (XRD) showed that the anatase-to-rutile phase transition began at ⟦S05⟧, with the rutile fraction increasing from ⟦S06⟧ to ⟦S07⟧ as the temperature rose from ⟦S12⟧ to ⟦S08⟧ (⟦S03⟧). The specific surface area decreased from ⟦S13⟧ to ⟦S09⟧, while the band gap narrowed from ⟦S14⟧ to ⟦S10⟧. These results suggest that annealing temperature is a dominant factor controlling both phase composition and optical response, although the underlying mechanism remains under debate ⟦S02⟧.

### P004 · heading

## 2. Results

### P005 · para

The diffraction peak at 2θ = ⟦S19⟧° corresponds to the (⟦S20⟧) plane of anatase. After annealing at ⟦S16⟧, a new peak appeared at ⟦S21⟧°, which is assigned to the (⟦S22⟧) plane of rutile (⟦S15⟧). The volume fraction of rutile, estimated by the Spurr equation, reached ⟦S17⟧ ± ⟦S18⟧.
