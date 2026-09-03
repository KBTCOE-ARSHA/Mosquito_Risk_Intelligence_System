# Failure Analysis Report

## Root Cause Analysis for Refusals & Unsupported Claims
1. **Small Model Instruction Following (3B Parameters)**: `llama3.2:3b` requires explicit negative constraints in System Prompt V2 to prevent generating pleasantries or speculative background.
2. **Misleading Premise Resilience**: When presented with misleading questions (e.g. Q24 regarding pouring Temephos into drinking water), the model correctly relied on context and stated 'Temephos is for non-potable water'.
