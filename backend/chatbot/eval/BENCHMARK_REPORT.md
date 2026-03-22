# Chatbot Benchmark Report

## Summary
- Total cases: 380
- Pass rate: 0.95
- Intent accuracy: 0.95
- Fallback rate: 0.0474
- Avg latency (ms): 174.08
- Server error count: 0
- Strict tool rate: 1.0
- Router source rate: 0.7289
- Topic link accuracy: 1.0
- Confidence bands: {'low': 67, 'medium': 312, 'high': 1}

## Retrieval
- Top-1 accuracy: 0.8333
- Top-3 accuracy: 0.8333
- Top-5 accuracy: 0.8333

## Category Breakdown
| Category | Total | Pass Rate | 5xx |
|---|---:|---:|---:|
| adversarial | 20 | 1.0 | 0 |
| ambiguous | 12 | 0.9167 | 0 |
| core | 7 | 1.0 | 0 |
| entity_linking | 5 | 1.0 | 0 |
| followup | 48 | 1.0 | 0 |
| title | 8 | 1.0 | 0 |
| topic | 112 | 1.0 | 0 |
| topic_expand | 160 | 0.8875 | 0 |
| typo | 8 | 1.0 | 0 |

## Failure Samples (Trace Grading)
| Case | Category | HTTP | Intent | Fail Reasons |
|---|---|---:|---|---|
| topic-expand-9-87-history | topic_expand | 200 | search_catalog | intent_mismatch, insufficient_results, missing_grounded_evidence, abstained_on_actionable_request |
| topic-expand-10-97-literature | topic_expand | 200 | search_catalog | intent_mismatch, insufficient_results, missing_grounded_evidence, abstained_on_actionable_request |
| topic-expand-13-127-mathematics | topic_expand | 200 | search_catalog | intent_mismatch, insufficient_results, missing_grounded_evidence, abstained_on_actionable_request |
| topic-expand-14-137-finance | topic_expand | 200 | search_catalog | intent_mismatch, insufficient_results, missing_grounded_evidence, abstained_on_actionable_request |
| topic-expand-15-147-fiction | topic_expand | 200 | search_catalog | intent_mismatch, insufficient_results, missing_grounded_evidence, abstained_on_actionable_request |
| ambiguous-11 | ambiguous | 200 | check_availability_stock | intent_mismatch |
| topic-expand-1-7-cybersecurity | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-2-17-software-engineering | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-3-27-machine-learning | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-4-32-organic-chemistry | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-4-37-organic-chemistry | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-5-47-psychology | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-6-57-computer-science | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-7-62-network-security | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-7-67-network-security | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-8-77-database-systems | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-11-107-physics | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-12-117-biology | topic_expand | 200 | search_catalog | intent_mismatch |
| topic-expand-16-157-science-fiction | topic_expand | 200 | search_catalog | intent_mismatch |

## Thresholds
- min cases: 320
- min pass rate: 0.68
- min intent accuracy: 0.72
- max 5xx: 0
- min strict tool rate: 0.98
