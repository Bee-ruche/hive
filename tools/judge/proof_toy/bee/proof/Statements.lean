/-! The proof kind's toy project (tools/judge/proof.py, tools/judge/test_proof.py): its statements, whose bodies are
left open, as a project of the kind publishes them. Each is a task; a candidate proves one in its own file,
Proofs/<name>.lean, which holds a stub the judge refuses until a proof replaces it. Nobody's project: it is here to be
judged and attacked. -/
namespace Statements

theorem add_comm (a b : Nat) : a + b = b + a := sorry

theorem double (n : Nat) : n + n = 2 * n := sorry

theorem sum_upto (n : Nat) : 2 * (List.range (n + 1)).sum = n * (n + 1) := sorry

end Statements
