/-! The proof judge's canary (tools/judge/proof.py): a statement of the kind's own, whose body is left open, as a
project publishes one. The question about the tip itself judges the canary's proof (Solution.lean) through every step a
candidate's judgement takes, so that a machine that cannot judge says so before any candidate is charged. -/
namespace BeeCanary

theorem zero_add (n : Nat) : 0 + n = n := sorry

end BeeCanary
