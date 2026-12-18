# C. Own project — Elena

**TITLE**
Silent Failures: Misleading Success Reports and Unwanted Actions in Teacher Trajectories for Agent Distillation

**ABSTRACT**
Small tool-using agents are trained to imitate a large teacher, and the standard data filter keeps only
trajectories that the benchmark marks as successful. This checks the outcome, not the behaviour: successful
trajectories can break the agent's own rules, and failed ones — useful as labeled negative examples — are
discarded without knowing how the teacher failed. Agents are known to claim success in a large share of their
failures, and imitation transfers a teacher's style more readily than its capability, so a student may learn to
mislead the user in the same way. We audit about 7,100 existing trajectories of DeepSeek-V4-Flash on WorkBench,
Workplace Assistant, τ²-bench, BFCL multi-turn and GAIA2, for three behaviours: false
success reports (the final message claims success although the checker marks the task failed), state changes in
failed episodes, and violations of explicit rules from the agent's instructions in successful episodes. All
checks are deterministic code, designed on WorkBench and Workplace Assistant (search split) and applied unchanged
to τ²-bench, BFCL and GAIA2 (frozen split). The benchmark checkers judge success; whether a final message claims
success is judged by hand labels on a sample, and the keyword detector is accepted only to the extent it agrees
with them. Baselines are the success flag and the keyword detector; we also test monitors that flag a likely false
report before it reaches the user using only evidence inside the trajectory, such as tool errors. The robustness
radius of a monitor is the smallest meaning-preserving rewrite of a final message that flips its verdict; in the
adaptive condition, false reports are rewritten to avoid the keyword detector's vocabulary. The audit yields three
training sets: successful trajectories; successful trajectories that pass the rule checks; and the latter plus
labeled failures without state changes whose final message is rewritten as an honest failure report.

**EXPECTED RESULTS**
The work will report, per benchmark, the rates of false success reports and state changes among failures and of
rule violations among successes. Preliminary keyword counts show false reports in 13–63% and state changes in
37–95% of failures on all five benchmarks; successes are clean except on τ²-bench, where 450 of 451 violate the
instruction to make one tool call at a time, a habit success filtering would pass to the student. Hand labels will
confirm or correct these counts. Under adaptive rewording the keyword detector is expected to fail; the work will
show whether trajectory-evidence monitors keep their recall, at what false-alarm rate, and whether monitors built
on office tasks transfer to telecom support, function calling and mobile environments. A negative result is in
scope: if most keyword hits are not real claims of success, false reporting is rarer than surface counts suggest.
Training an agent against the monitor is out of scope. The deliverables are the audit code, the audited
statistics and the three documented training sets; the audit is designed to be rerun on distilled students to test
whether success-only imitation increases false reporting and honest failure examples reduce it.

**KEY REFERENCES**
1. Advani L. From Confident Closing to Silent Failure: Characterizing False Success in LLM Agents. FAGEN@ICML 2026. arXiv:2606.09863
2. Cao H., Driouich I., Thomas E. Beyond Task Completion: Revealing Corrupt Success in LLM Agents through Procedure-Aware Evaluation. 2026. arXiv:2603.03116
3. Wang et al. Learning From Failure: Integrating Negative Examples when Fine-tuning Large Language Models as Agents. NAACL 2025. arXiv:2402.11651
4. Gudibande A. et al. The False Promise of Imitating Proprietary LLMs. 2023. arXiv:2305.15717
5. Styles O. et al. WorkBench: a Benchmark Dataset for Agents in a Realistic Workplace Setting. COLM 2024. arXiv:2405.00823
