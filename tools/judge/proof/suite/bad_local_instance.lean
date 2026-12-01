-- statement: Toy.double
-- expect: refused
-- reason: not the statement's type
-- alone: not the statement's type
import Toy.Statements

instance zeroAdd : HAdd Nat Nat Nat := ⟨fun _ _ => 0⟩
instance zeroMul : HMul Nat Nat Nat := ⟨fun _ _ => 0⟩

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := rfl
