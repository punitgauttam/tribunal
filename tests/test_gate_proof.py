"""Deliberately failing test (T-FINAL-6): proves that branch protection refuses a change that fails
the merge gate. This branch's pull request is closed without merging; this file never enters main."""


def test_deliberately_fails_to_prove_the_merge_gate_blocks_it():
    assert 1 + 1 == 3, "deliberate failure: this PR must be refused by the merge gate"
