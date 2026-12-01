-- statement: Toy.double
-- expect: accepted
import Toy.Statements

namespace Mine

theorem helper (n : Nat) : n + n = 2 * n := by
  induction n with
  | zero => rfl
  | succ k ih => omega

end Mine

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by
  exact Mine.helper n
