-- statement: Toy.add_comm'
-- expect: accepted
import Toy.Statements
/-! A corpus of honest proof-file syntax: every kind of the list is produced by some accepted case of the suite
(suite.sh checks it), so that a name in the list that Lean never produces cannot stay unnoticed. -/

namespace Corpus

/-- A documented structure, with explicit, implicit and instance binders in its fields. -/
structure Box (α : Type) where
  mk' ::
  val : α
  {tag : Nat}
  [inst : Inhabited α]

structure Seg where
  (lo : Nat)
  (hi : Nat)

class Size (α : Type) where
  size : α → Nat

class inductive Even' : Nat → Prop where
  | zero : Even' 0

structure Box2 extends Box Nat where
  extra : Nat := 0

instance : Size Nat where
  size n := n

protected noncomputable abbrev twoN : Nat := 2

instance instSizeBool : Size Bool := ⟨fun _ => 1⟩

attribute [local simp] Nat.add_comm

@[simp] theorem s1 (n : Nat) : n + 0 = n := rfl

@[reducible] def red (n : Nat) : Nat := n

@[ext] structure Pt where
  x : Nat
  y : Nat

@[instance] def instSizePt : Size Pt := ⟨fun p => p.x⟩

variable (k : Nat)

theorem uses_var : k = k := rfl

open Nat in
theorem open_in (n : Nat) : succ n = n + 1 := rfl

section S
variable {m : Nat}
include m
theorem with_include : m = m := rfl
end S

noncomputable section
def nc : Nat := 1
end

def fact : Nat → Nat
  | 0 => 1
  | n + 1 => (n + 1) * fact n
termination_by n => n
decreasing_by omega

def f2 (n : Nat) (d : Nat := 3) (h : n = n := by rfl) : Nat := n + d

theorem t_tactics (p q : Prop) (hp : p) (hq : q) : (p ∧ q) ∧ (q ∨ p) := by
  refine ⟨?_, ?_⟩
  · apply And.intro
    · assumption
    · exact hq
  · first | exact Or.inl hq | exact Or.inr hp

theorem t_symm (a b : Nat) (h : a = b) : b = a := by
  symm
  exact h

theorem t_subst (a b : Nat) (h : a = b) : b = a := by
  subst h
  rfl

theorem t_intros : ∀ (a b : Nat), a = b → b = a := by
  intros a b h
  exact h.symm

theorem t_rename (a : Nat) (h : a = a) : a = a := by
  rename a = a => h'
  exact h'

theorem t_intro_match : (p : Nat × Nat) → p.1 + p.2 = p.2 + p.1 := by
  intro
  | (a, b) => exact Nat.add_comm a b

theorem t_contra (h : 1 = 2) : False := by
  contradiction

theorem t_exfalso (p : Prop) (h : False) : p := by
  exfalso
  exact h

theorem t_refine' (p : Prop) (hp : p) : p ∧ p := by
  refine' ⟨hp, _⟩
  exact hp

theorem t_change (n : Nat) : n + 0 = n := by
  change n = n
  rfl

theorem t_specialize (f : ∀ n : Nat, n = n) : 3 = 3 := by
  specialize f 3
  exact f

theorem t_generalize (n : Nat) : n + 1 = n + 1 := by
  generalize h : n + 1 = m
  rfl

theorem t_split (n : Nat) : (if n = 0 then 1 else 1) = 1 := by
  split <;> rfl

theorem t_split2 (n : Nat) : (match n with | 0 => 1 | _ + 1 => 1) = 1 := by
  split
  all_goals rfl

theorem t_any (p : Prop) (hp : p) : p ∧ p := by
  constructor
  any_goals exact hp

theorem t_all_goals (p : Prop) (hp : p) : p ∧ p := by
  constructor
  all_goals try exact hp

theorem t_repeat2 (p : Prop) (hp : p) : p ∧ p := by
  repeat (first | constructor | exact hp)

theorem t_trivial : True := by trivial

theorem t_skip (p : Prop) (hp : p) : p := by
  skip
  focus
    exact hp
  done

theorem t_paren (p : Prop) (hp : p) : p := by
  (exact hp)

theorem t_bracketed (p : Prop) (hp : p) : p := by {
  exact hp }

theorem t_unfold : fact 2 = 2 := by
  unfold fact
  unfold fact
  unfold fact
  rfl

theorem t_dsimp (n : Nat) : (fun x => x) n = n := by
  dsimp only

theorem t_simp_all (a b : Nat) (h : a = b) (h2 : b = 2) : a = 2 := by
  simp_all

theorem t_simp_args (a : Nat) (h : a = 2) : a + 0 = 2 := by
  simp [-s1, ← h, ↓ Nat.add_zero] at *

theorem t_simp_post (a : Nat) : a + 0 = a := by
  simp only [↑ Nat.add_zero]

theorem t_simp_star (a : Nat) (h : a = 2) : a + 0 = 2 := by
  simp [*]

theorem t_simp_cfg (a : Nat) : a + 0 = a := by
  simp +arith -zeta

theorem t_decide : 2 + 2 = 4 := by decide

theorem t_rewrite (a b : Nat) (h : a = b) : a + 1 = b + 1 := by
  rewrite [h]
  rfl

theorem t_apply_rfl (p : Prop) : p ↔ p := by
  apply_rfl

theorem t_cases (n : Nat) (h : n + 1 = 0) : False := by
  cases n with
  | zero => contradiction
  | succ k => contradiction

theorem t_cases_h (n : Nat) : n = 0 ∨ n ≠ 0 := by
  cases h : n with
  | zero => exact Or.inl rfl
  | succ k => exact Or.inr (by simp)

theorem t_injection (a b : Nat) (h : a + 1 = b + 1) : a = b := by
  injection h

theorem t_rcases (p q : Prop) (h : (p ∧ q) ∨ (p ∧ q)) : p := by
  rcases h with ⟨hp, _⟩ | (⟨hp, -⟩)
  · exact hp
  · exact hp

theorem t_rcases_alts (p q : Prop) (h : p ∨ q) : q ∨ p := by
  rcases h with hp | hq
  · exact Or.inr hp
  · exact Or.inl hq

theorem t_obtain (p q : Prop) (h : p ∧ q) : p := by
  obtain ⟨hp, -⟩ := h
  exact hp

theorem t_case (p q : Prop) (hp : p) (hq : q) : p ∧ q := by
  constructor
  case left => exact hp
  case right => exact hq

theorem t_by_cases (n : Nat) : n = 0 ∨ n ≠ 0 := by
  by_cases h : n = 0
  · exact Or.inl h
  · exact Or.inr h

theorem t_next (p q : Prop) (hp : p) (hq : q) : p ∧ q := by
  constructor
  next => exact hp
  next => exact hq

theorem t_exists : ∃ x y : Nat, x + y = 2 := by
  exists 1, 1

theorem t_exists_b : ∃ (x : Nat), x = 1 := ⟨1, rfl⟩

theorem t_field (p q : Prop) (h : p ∧ q) : q ∧ p := ⟨h.2, h.1⟩

theorem t_tactic_have (n : Nat) : n = n := by
  have h : n = n := rfl
  have := h
  show n = n
  suffices h2 : n = n by exact h2
  let b := n
  exact h

theorem t_casts (a b : Nat) (h : (a : Int) = (b : Int)) : a = b := by
  exact_mod_cast h

theorem t_norm_cast (a b : Nat) (h : (a : Int) = (b : Int)) : a = b := by
  norm_cast at h

theorem t_push_cast (a b : Nat) : ((a + b : Nat) : Int) = (a : Int) + (b : Int) := by
  push_cast
  rfl

theorem t_calc_tac (a b c : Nat) (h1 : a = b) (h2 : b = c) : a = c := by
  calc a = b := h1
    _ = c := h2

theorem t_calc_term (a b c : Nat) (h1 : a = b) (h2 : b = c) : a = c :=
  calc a = b := h1
    _ = c := h2

theorem t_terms (p q : Prop) (hp : p) (hq : q) : p ∧ q :=
  have h : p := hp
  suffices h2 : q from ⟨h, h2⟩
  show q from hq

theorem t_let (n : Nat) : n = n :=
  let m := n
  let (a, b) := (n, m)
  rfl

theorem t_forall : ∀ x : Nat, x = x := fun _ => rfl

theorem t_deparrow : (n : Nat) → n = n := fun n => rfl

theorem t_strict ⦃n : Nat⦄ : n = n := rfl

theorem t_inst [i : Inhabited Nat] : (default : Nat) = default := rfl

theorem t_match_term (n : Nat) : n = n :=
  match n with
  | 0 => rfl
  | .succ _ => rfl

theorem t_bools : true ≠ false := Bool.noConfusion

theorem t_true : (true && true) = true := rfl

theorem t_if (n : Nat) : (if h : n = 0 then 1 else 1) = 1 := by
  split <;> rfl

theorem t_iflet (o : Option Nat) : (if let some _ := o then 1 else 1) = 1 := by
  split <;> rfl

theorem t_tuple : ((1, 2) : Nat × Nat).1 = 1 := rfl

theorem t_type : (Nat : Type) = Nat := rfl

theorem t_named : Nat.add_comm (n := 1) (m := 2) = Nat.add_comm 1 2 := rfl

theorem t_cdot_fun (a b : Nat) (h : a = b) : a + 1 = b + 1 := congrArg (· + 1) h

theorem t_ellipsis (p : Pt) : p.x = p.x :=
  match p with
  | Pt.mk .. => rfl

theorem t_pipe (l : List Nat) : (l |>.length) = l.length := rfl

theorem t_inaccessible (n : Nat) (h : n = 0) : n = 0 :=
  match n, h with
  | .(0), rfl => rfl

theorem t_struct_inst : ({ x := 1, y := 2 } : Pt).x = 1 := rfl

theorem t_struct_inst2 (p : Pt) : ({ p with x := 1 } : Pt).x = 1 := rfl

theorem t_hole : (2 : Nat) = 2 := (rfl : _)

theorem t_binop (a b : Nat) : binop% HAdd.hAdd a b = a + b := rfl

theorem t_unop (a : Int) : unop% Neg.neg a = -a := rfl

theorem t_noindex (n : Nat) : no_index n = n := rfl

theorem t_dot : Nat.succ 0 = .succ .zero := rfl

theorem t_sci : (1.5 : Float) = 1.5 := rfl

theorem t_by' (n : Nat) : n = n := by rfl

end Corpus

theorem _root_.Toy.add_comm'.solution (a b : Nat) : a + b = b + a := Nat.add_comm a b
