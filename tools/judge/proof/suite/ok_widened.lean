-- statement: Toy.double
-- expect: accepted
import Toy.Statements
/-! Tactics that are shorthand for what the list already allows: simpa, rintro, left and right, rwa, congr, funext,
a tactic match, nomatch, ▸, rename_i and repeat'. -/

namespace Widened

theorem w_simpa (n : Nat) (h : n + 0 = 3) : n = 3 := by simpa using h

theorem w_rintro (p q : Prop) : p ∧ q → q ∧ p := by
  rintro ⟨hp, hq⟩
  exact ⟨hq, hp⟩

theorem w_rintro_binder : ∀ n : Nat, n = n := by
  rintro (n : Nat)
  rfl

theorem w_left (p q : Prop) (hp : p) : p ∨ q := by
  left
  exact hp

theorem w_right (p q : Prop) (hq : q) : p ∨ q := by
  right
  exact hq

theorem w_rwa (a b : Nat) (h : a = b) (hb : b = 3) : a = 3 := by
  rwa [h]

theorem w_congr (f : Nat → Nat) (a b : Nat) (h : a = b) : f a = f b := by
  congr

theorem w_funext : (fun n : Nat => n + 0) = (fun n => n) := by
  funext n
  simp

theorem w_nomatch (h : False) : 1 = 2 := nomatch h

theorem w_match (n : Nat) : n = n := by
  match n with
  | 0 => rfl
  | _ + 1 => rfl

theorem w_subst (a b : Nat) (h : a = b) (p : a = 3) : b = 3 := h ▸ p

theorem w_rename_i : ∀ (a : Nat), a = a := by
  intro _
  rename_i a
  rfl

theorem w_repeat' (p : Prop) (hp : p) : p ∧ p ∧ p := by
  repeat' constructor
  all_goals exact hp

end Widened

theorem _root_.Toy.double.solution (n : Nat) : n + n = 2 * n := by omega
