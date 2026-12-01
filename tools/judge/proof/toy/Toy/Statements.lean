/-! The proof judge's toy project: statements whose bodies are left open, as a project of the kind « prove » publishes
them. Each is a task; a candidate proves one in a file of its own. -/
namespace Toy

theorem add_comm' (a b : Nat) : a + b = b + a := sorry

theorem double (n : Nat) : n + n = 2 * n := sorry

universe u

theorem id_eq' {α : Sort u} (a : α) : id a = a := sorry

theorem sum_upto (n : Nat) : 2 * (List.range (n + 1)).sum = n * (n + 1) := sorry

end Toy
