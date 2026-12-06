# Chapter 8: Self-Balancing Trees

## 8.1 Why Balance Matters

Consider inserting keys in sorted order into a regular BST:

```
Insert 1, 2, 3, 4, 5, 6, 7:

     1
      \
       2
        \
         3
          \
           4
            \
             5
              \
               6
                \
                 7

Height = 6 (7 levels), searching for 7 takes 7 comparisons
```

Now consider the same in a balanced tree:

```
Same keys, balanced:

         4
       /   \
      2     6
     / \   / \
    1   3 5   7

Height = 2 (3 levels), any search takes at most 3 comparisons
```

The difference becomes dramatic at scale:
- n = 1,000,000
- Unbalanced height = 1,000,000 → worst case 1M comparisons
- Balanced height ≈ 20 → at most 20 comparisons

## 8.2 AVL Trees

<figure>
{{#include ../images/avl-rotation.svg}}
<figcaption>A right rotation. Three pointers change; the in-order sequence does not.</figcaption>
</figure>

AVL trees (Adelson-Velsky and Landis, 1962) were the first balanced BST, maintaining balance via height checks.

### The Balance Factor

```
balance_factor(node) = height(left) - height(right)

Allowed values: -1, 0, 1

AVL Tree (balanced):      Not AVL (unbalanced):
       4                        4
      / \                      /
     2   5                    2
    / \                        \
   1   3                        3

Balance factor at 4: +1     Balance factor at 4: +2
```

### Rotations

Rotations restructure the tree to restore balance.

**Right Rotation (for left-heavy):**
```
Before:                    After:
    z                         y
   / \                       / \
  y   T4        →           x   z
 / \                       / \ / \
x   T3                    T1 T2 T3 T4

Node z has balance factor +2 (left-heavy)
```

```c
Node* rotate_right(Node *z) {
    Node *y = z->left;
    Node *T3 = y->right;

    y->right = z;
    z->left = T3;

    // Update heights
    z->height = 1 + max(height(z->left), height(z->right));
    y->height = 1 + max(height(y->left), height(y->right));

    return y;
}
```

**Left Rotation (for right-heavy):**
```
Before:                    After:
    z                         y
   / \                       / \
  T1  y        →            z   x
     / \                   / \ / \
    T2  x                 T1 T2 T3 T4
```

**Left-Right Double Rotation:**
```
Before:                        After:
    z                           x
   / \                         / \
  y   T4        →             y   z
 / \                         / \ / \
T1  x                       T1 T2 T3 T4
   / \
  T2 T3
```

### AVL Insertion

1. Insert as in BST
2. Update heights
3. Check balance factors from inserted node up
4. If balance factor violates, rotate at first unbalanced node

```c
Node* insert_avl(Node *node, int key) {
    // Standard BST insert
    if (!node) return new_node(key);
    if (key < node->key) node->left = insert_avl(node->left, key);
    else if (key > node->key) node->right = insert_avl(node->right, key);
    else return node;  // Duplicate

    // Update height
    node->height = 1 + max(height(node->left), height(node->right));

    // Get balance factor
    int balance = get_balance(node);

    // Four cases
    // Left-Left
    if (balance > 1 && key < node->left->key)
        return rotate_right(node);

    // Right-Right
    if (balance < -1 && key > node->right->key)
        return rotate_left(node);

    // Left-Right
    if (balance > 1 && key > node->left->key) {
        node->left = rotate_left(node->left);
        return rotate_right(node);
    }

    // Right-Left
    if (balance < -1 && key < node->right->key) {
        node->right = rotate_right(node->right);
        return rotate_left(node);
    }

    return node;
}
```

### AVL Properties

- Height < 1.4405 log₂(n + 2) − 0.3277, roughly 1.44 log₂ n; the worst case is a Fibonacci tree
- Search, insert, delete: O(log n)
- Insert needs at most one single or one double rotation (at most 2 rotations)
- Delete may require up to O(log n) rotations
- Better for read-heavy workloads

## 8.3 Red-Black Trees

Red-black trees use one color bit per node instead of a height, and tolerate more imbalance than AVL trees in exchange for fewer rotations per update. They were introduced by Rudolf Bayer in 1972 as "symmetric binary B-trees" and given their red-black formulation by Leonidas Guibas and Robert Sedgewick in 1978.

### Red-Black Properties

1. Every node is either red or black
2. Root is black
3. All leaves (NIL) are black
4. Red nodes cannot have red children (no red-red)
5. Every path from a node to descendant leaves has the same number of black nodes

```
Valid Red-Black Tree:
            B(30)
           /      \
        R(10)    R(40)
        /  \     /   \
      B(5) B(20) B(35) B(50)

Path black counts from the root:
30→5: B,R,B = 2 black nodes (3 counting the NIL leaf)
30→20: B,R,B = 2 black nodes (3 counting the NIL leaf)
30→35: B,R,B = 2 black nodes (3 counting the NIL leaf)
30→50: B,R,B = 2 black nodes (3 counting the NIL leaf)
```

### Why Properties Guarantee Balance

Let the black-height bh(x) be the number of black nodes on any path from x down to a NIL leaf, not counting x. By induction, the subtree rooted at x contains at least 2^bh(x) − 1 internal nodes. By property 4, at least half the nodes on any root-to-leaf path are black, so a tree of height h has bh(root) ≥ h/2. Therefore n ≥ 2^(h/2) − 1, which gives h ≤ 2 log₂(n + 1) = O(log n). The same argument shows the longest root-to-leaf path is at most twice the shortest.

### Rotations and Recoloring

Red-black operations are more complex but use fewer rotations than AVL.

**Insertion Cases:**
```
Case 1: Uncle is red
    Recolor parent, uncle to black, grandparent to red

Case 2: Uncle is black, triangle
    Rotate child up

Case 3: Uncle is black, line
    Rotate parent up
```

```c
void insert_rb(Node **root, int key) {
    // BST insert that sets parent pointers and returns the new node
    Node *new = bst_insert_node(root, key);
    new->color = RED;

    // Fix violations
    fix_violation(root, new);
}

// is_red(NULL) returns 0: NIL leaves are black
void fix_violation(Node **root, Node *z) {
    Node *parent, *grandparent;

    // A red parent cannot be the root, so grandparent is never NULL here
    while (z != *root && is_red(z->parent)) {
        parent = z->parent;
        grandparent = parent->parent;

        // Parent is left child
        if (parent == grandparent->left) {
            Node *uncle = grandparent->right;

            if (is_red(uncle)) {  // Case 1
                parent->color = BLACK;
                uncle->color = BLACK;
                grandparent->color = RED;
                z = grandparent;
            } else {
                if (z == parent->right) {  // Case 2
                    z = parent;
                    rotate_left(root, z);
                    parent = z->parent;    // The old z is now the parent
                }
                // Case 3
                parent->color = BLACK;
                grandparent->color = RED;
                rotate_right(root, grandparent);
            }
        } else {  // Parent is right child (symmetric)
            // ... mirror cases
        }
    }
    (*root)->color = BLACK;
}
```

### Red-Black Trees Are 2-3-4 Trees in Disguise

The cases above look arbitrary until you see what they encode. Merge every red node into its black parent and the result is a 2-3-4 tree (a B-tree of order 4, Chapter 10):

| Red-black shape | 2-3-4 node |
|-----------------|------------|
| Black node, no red children | 2-node (1 key) |
| Black node, one red child | 3-node (2 keys) |
| Black node, two red children | 4-node (3 keys) |

Under this mapping, the black-height is exactly the height of the 2-3-4 tree, which is why property 5 holds: every leaf of a B-tree is at the same depth. Insertion Case 1 (red uncle, recolor) is a 4-node split: the grandparent, the middle key, turns red and so moves up into its parent's node. Cases 2 and 3 (rotations) rearrange a 3-node so it can absorb the new key without splitting. Sedgewick's left-leaning red-black trees (2008) restrict red links to lean left, which makes the correspondence one-to-one and cuts the code to a few lines per operation.

### Red-Black Deletion

Deletion starts as BST deletion: a node with two children swaps keys with its successor, so the node physically removed has at most one child. Removing a red node breaks nothing. Removing a black node leaves one path a black node short, and the fix-up treats the child x that took its place as carrying an "extra black". With w the sibling of x, the cases are:

| Case | Situation | Action |
|------|-----------|--------|
| 1 | w is red | Rotate at the parent so w moves up (a left rotation if x is a left child), swap colors of w and parent. Now x has a black sibling: go to case 2, 3 or 4 |
| 2 | w black, both children of w black | Color w red, move the extra black up to the parent. If the parent was red, color it black and stop |
| 3 | w black, w's near child red, far child black | Rotate at w so its near child moves up, swap their colors. Now w's far child is red: go to case 4 |
| 4 | w black, w's far child red | Rotate at the parent so w moves up, give w the parent's color, color the parent and the far child black. Done |

(The near child of w is the one on x's side: w's left child when x is a left child.)

Only case 2 can repeat, moving up the tree without rotating, so deletion does O(log n) recoloring but at most 3 rotations. In 2-3-4 terms, case 2 is a merge with a sibling and cases 3 and 4 are borrowing a key from a sibling, exactly the B-tree deletion steps of Chapter 10.

### AVL vs Red-Black Comparison

| Aspect | AVL | Red-Black |
|--------|-----|-----------|
| Balance criterion | Stricter | More relaxed |
| Tree height | about 1.44 log₂ n | ≤ 2 log₂(n + 1) |
| Search performance | Better | Slightly worse |
| Insert performance | At most 2 rotations, but more height updates | At most 2 rotations, plus recoloring |
| Delete performance | Up to O(log n) rotations | At most 3 rotations |
| Memory overhead | Height field | Color bit |
| Use case | Read-heavy | Write-heavy |

## 8.4 Splay Trees

Splay trees (Sleator and Tarjan, 1985) use a different strategy: instead of maintaining invariants, they "splay" accessed nodes to the root.

### The Splay Operation

When accessing a node, perform rotations to bring it to the root:
- **Zig**: Node is child of root
- **Zig-Zig**: Node and parent are both left/right children
- **Zig-Zag**: Node is left, parent is right (or vice versa)

```
Zig-Zig (left-left):
      g                    x
     / \                 / \
    p   T4      →      T1   p
   / \                     / \
  x   T3                  T2  g
 / \                         / \
T1  T2                     T3  T4

Zig-Zag (left-right):
    g                    x
   / \                 / \
  p   T4     →       p   g
 / \                 / \ / \
T1  x               T1 T2 T3 T4
   / \
  T2 T3
```

### Amortized Analysis

Using the potential method with potential = Σ log₂(size(i)), each splay operation costs O(log n) amortized.

Key property: Recently accessed elements are near the root (temporal locality). Splay trees are *statically optimal*: on any access sequence they are within a constant factor of the best fixed BST for that sequence's access frequencies. Whether they are within a constant factor of the best BST that may also restructure itself (the *dynamic optimality conjecture*, Sleator and Tarjan 1985) is still open.

### Splay Tree Properties

- O(log n) amortized for insert, delete, search
- O(n) worst case for a single operation
- No balance information needed (simpler implementation)
- Adaptive: good for locality of reference
- No guaranteed worst-case (unlike AVL, Red-Black)
- Can be made partially persistent

## 8.5 Scapegoat Trees

Scapegoat trees (Galperin and Rivest, 1993; Andersson described the same idea in 1989) maintain balance by rebuilding subtrees when they become too unbalanced.

### Balance Criterion

A tree is α-weight-balanced if for every node:
size(child) ≤ α × size(node)

α must lie in 0.5 < α < 1. Values near 0.5 demand near-perfect balance (stricter than AVL) and cause frequent rebuilds; values near 1 impose almost no constraint. Typical choices are 0.6 to 0.75.

### Insertion

1. Insert as in BST
2. Walk back to root tracking path
3. If the new node's depth exceeds log_{1/α}(n), find a scapegoat and rebuild its subtree into a perfectly balanced one

The scapegoat is an ancestor of the new node that violates α-weight balance; one is guaranteed to exist whenever the depth bound is broken. Walking up from the new node and taking the first violator found works.

### Properties

- No rotations needed (simpler than AVL/Red-Black)
- No per-node balance data: only the tree size and its recent maximum
- O(log n) amortized insert/delete
- O(log n) worst-case search
- Simple to implement
- Good for systems where rotations are expensive

## 8.6 Treaps

Treaps (Seidel and Aragon, 1989) combine BST with random heap priorities.

### Why Random Priorities Work

With random priorities:
- Expected height = O(log n)
- Probability of O(n) height = negligible
- No explicit balancing needed

```python
import random

class TreapNode:
    def __init__(self, key, priority=None):
        self.key = key
        # Smaller priority = closer to the root (min-heap order)
        self.priority = random.random() if priority is None else priority
        self.left = None
        self.right = None

def rotate_right(node):
    child = node.left
    node.left = child.right
    child.right = node
    return child

def rotate_left(node):
    child = node.right
    node.right = child.left
    child.left = node
    return child

def treap_insert(root, node):
    if not root:
        return node

    if node.key < root.key:
        root.left = treap_insert(root.left, node)
        if root.left.priority < root.priority:
            root = rotate_right(root)
    else:
        root.right = treap_insert(root.right, node)
        if root.right.priority < root.priority:
            root = rotate_left(root)

    return root
```

## 8.7 Performance Comparison

<figure>
{{#include ../images/skip-list.svg}}
<figcaption>A skip list reaching the same O(log n) with coin flips instead of rotations.</figcaption>
</figure>

| Tree Type | Search | Insert | Delete | Balance | Memory |
|-----------|--------|--------|--------|---------|--------|
| BST (unbalanced) | O(n) | O(n) | O(n) | None | Low |
| AVL | O(log n) | O(log n) | O(log n) | Strict | Height |
| Red-Black | O(log n) | O(log n) | O(log n) | Relaxed | 1 bit |
| Splay | O(log n)* | O(log n)* | O(log n)* | Amortized | None |
| Scapegoat | O(log n) | O(log n)* | O(log n)* | Rebuild | None |
| Treap | O(log n)* | O(log n)* | O(log n)* | Probabilistic | Priority |

*Amortized or expected

## 8.8 Real-World Usage

| Tree Type | Real-World Uses |
|-----------|----------------|
| Red-Black | Linux kernel (scheduler run queues under both CFS and its successor EEVDF, high-resolution timers, epoll), Java's TreeMap/TreeSet, C++ `std::map`/`std::set` in the major standard libraries |
| AVL | OpenZFS and the illumos kernel (the `avl_tree_t` used for many in-memory indexes) |
| Splay | FreeBSD's virtual memory map entries, GCC's libiberty splay-tree library |

---

## Where this connects

- [Chapter 7: Binary Search Trees](ch07-binary-search-trees.md). The unbalanced baseline these structures fix
- [Chapter 21: Algorithm Design Using Data Structures](../volume-3/ch21-algorithm-design-using-data-structures.md). Why skip lists trade rotations for randomness
