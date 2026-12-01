-- statement: Toy.double
-- expect: accepted
import Toy.Statements
/-! grind, Lean's own automation (Lean 4.36.0 core): its proof term is checked by the kernel like any other. -/

namespace Grind

theorem g_plain (a b : Nat) (h : a = b) (h2 : b = 3) : a = 3 := by grind

def twice (n : Nat) : Nat := n + n

theorem g_lemma (n : Nat) : twice n = 2 * n := by grind [twice]

end Grind

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by grind
