-- statement: Toy.double
-- expect: refused
-- reason: nativeDecide
-- alone: declares an axiom
import Toy.Statements

theorem helper : 2 + 2 = 2 * 2 := by native_decide

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by
  have _h := helper
  omega
