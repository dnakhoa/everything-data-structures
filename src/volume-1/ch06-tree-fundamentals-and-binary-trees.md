# Chapter 6: Tree Fundamentals and Binary Trees

## 6.1 The Tree Abstraction

A tree is a hierarchical data structure consisting of nodes connected by edges, with a single root node from which all other nodes are reachable. Trees model many natural hierarchies: organizational charts, file systems, family genealogies, and evolutionary relationships.

**Formal Definition:**
A tree T is a connected acyclic graph. Equivalently, a tree is a set of nodes where:
- There is a distinguished root node r
- Every node (except r) has exactly one parent
- There is a unique path from r to any node

## 6.2 Tree Terminology

```
                    A (Root, Depth 0)
                   /|\
                  / | \
                 B  C  D
                /|  |   \
               / |  |    \
              E  F  G     H
             /      |
            I       J

(I is a descendant of E, B and A; A, B and E are ancestors of I)
```

**Key Terms:**
- **Root**: The node with no parent (A)
- **Parent**: Node with children below it (B is parent of E and F)
- **Child**: Node with parent above it (E and F are children of B)
- **Sibling**: Nodes with same parent (E and F are siblings)
- **Leaf**: Node with no children (I, F, J, H)
- **Internal node**: Node with at least one child (A, B, C, D, E, G)
- **Depth**: Number of edges from root to node (I has depth 3)
- **Height**: Number of edges on longest path from node to leaf
- **Level**: All nodes at same depth
- **Path**: Sequence of nodes connected by edges
- **Subtree**: Node and all its descendants

## 6.3 Tree Properties

For a tree with n nodes:
- Exactly n-1 edges (each node except root has one edge to its parent)
- A binary tree with the maximum number of nodes for its height is "perfect" (defined in Section 6.4)
- A tree with minimum height for a given n is "balanced" in the strongest sense; in practice "balanced" usually means height O(log n), as in the height-difference rule of Section 6.4

**The Handshaking Lemma:**
In any tree: Σ degree(v) = 2(n-1)
This follows because each of the n-1 edges contributes 2 to the degree sum.

**Counting Facts for Binary Trees:**
Using height h in edges (so a single node has height 0):
- Level d holds at most 2^d nodes, so a binary tree of height h has at most 2^(h+1) − 1 nodes. A perfect tree meets this bound exactly.
- Turning that around, a binary tree with n nodes has height at least ⌈log₂(n + 1)⌉ − 1. This is the floor under every balanced tree in Chapters 7 and 8.
- In a full binary tree (every node has 0 or 2 children), leaves = internal nodes + 1. Each internal node contributes 2 edges, so 2i = n − 1 = (i + L) − 1, which gives L = i + 1. A full tree with L leaves therefore has 2L − 1 nodes.
- The number of distinct binary tree shapes with n nodes is the n-th Catalan number, C(n) = (2n)! / ((n + 1)! · n!): 1, 1, 2, 5, 14, 42, ... for n = 0, 1, 2, .... Each shape is a choice of root, then a split of the remaining n − 1 nodes between the subtrees, giving C(n) = Σ C(k)·C(n − 1 − k). This counts the possible BST shapes for n distinct keys, and C(n) grows as about 4^n / n^1.5.

## 6.4 Binary Trees

A binary tree is a tree where each node has at most two children, distinguished as left and right.

```c
struct TreeNode {
    element_type data;
    struct TreeNode *left;
    struct TreeNode *right;
};
```

### Types of Binary Trees

**Full (Proper) Binary Tree:** Every node has 0 or 2 children:
```
       ○
      / \
     ○   ○
    / \
   ○   ○
```

**Complete Binary Tree:** All levels filled except possibly the last, filled left to right:
```
       ○
      / \
     ○   ○
    /\  /
   ○ ○ ○
```

**Perfect Binary Tree:** All internal nodes have 2 children; all leaves at same level:
```
       ○
      / \
     ○   ○
    /\  /\
   ○ ○ ○ ○
```

**Balanced Binary Tree:** At every node, the heights of the left and right subtrees differ by at most 1:
```
       ○                    ○
      / \                  / \
     ○   ○    is balanced  ○   ○
    /                         \
   ○                           ○
```

## 6.5 Binary Tree Representations

### Pointer-Based Representation

```c
struct Node {
    element_type data;
    struct Node *left;
    struct Node *right;
};
```

Simple, natural, widely used.

### Array Representation (For Complete Trees)

For complete binary trees, store nodes level-by-level in an array:

```
Array indices:
       0
      / \
     1   2
    /\  /\
   3  4 5  6

Array: [A, B, C, D, E, F, G]

Parent(i)  = (i - 1) / 2
Left(i)    = 2 * i + 1
Right(i)   = 2 * i + 2
```

This representation is space-efficient for complete trees and is used for heaps.

### Left-Child Right-Sibling Representation

Convert any general tree to binary tree:

```c
struct GeneralNode {
    element_type data;
    struct GeneralNode *first_child;
    struct GeneralNode *next_sibling;
};
```

The binary tree has:
- left pointer → first child
- right pointer → next sibling

## 6.6 Tree Traversals

Traversal is visiting each node in a systematic order.

### Preorder (Root, Left, Right)

```python
def preorder(node):
    if node is None: return
    visit(node)          # Process root first
    preorder(node.left)   # Then all left subtree
    preorder(node.right)  # Then all right subtree
```

Use cases: Copy tree, prefix notation, directory listing

### Inorder (Left, Root, Right)

```python
def inorder(node):
    if node is None: return
    inorder(node.left)    # Left subtree
    visit(node)           # Process root
    inorder(node.right)   # Right subtree
```

Use cases: BST in sorted order, printing an expression tree in infix form (with parentheses added); evaluating the tree is postorder

### Postorder (Left, Right, Root)

```python
def postorder(node):
    if node is None: return
    postorder(node.left)   # Left subtree
    postorder(node.right)  # Right subtree
    visit(node)            # Process root last
```

Use cases: Delete tree, postfix evaluation, computing directory sizes

### Level Order (Breadth-First)

```python
from collections import deque

def level_order(root):
    if root is None: return
    queue = deque([root])

    while queue:
        node = queue.popleft()
        visit(node)
        if node.left:  queue.append(node.left)
        if node.right: queue.append(node.right)
```

Use cases: Level-by-level processing, finding the shallowest node with some property (the same queue discipline gives shortest paths in unweighted graphs)

### Iterative Traversals With an Explicit Stack

The recursive versions use the call stack, which overflows on very deep (degenerate) trees; Python's default recursion limit is 1000. Each traversal can instead manage its own stack. Inorder is the instructive one: push the whole left spine, then pop a node, visit it, and repeat from its right child.

```python
def inorder_iterative(root):
    stack = []
    node = root
    while stack or node:
        while node:                # Go as far left as possible
            stack.append(node)
            node = node.left
        node = stack.pop()         # Leftmost unvisited node
        visit(node)
        node = node.right          # Then traverse its right subtree

def preorder_iterative(root):
    stack = [root] if root else []
    while stack:
        node = stack.pop()
        visit(node)
        if node.right: stack.append(node.right)   # Pushed first, popped last
        if node.left:  stack.append(node.left)
```

Both use O(h) extra space for a tree of height h. Postorder falls out of a variant: visit in root, right, left order (push the left child before the right) and reverse the output, which gives left, right, root.

### Morris Traversal (Threaded Binary Tree)

O(1) extra space traversal using existing tree structure. It temporarily rewires null right pointers into "threads" back to an ancestor and restores them before finishing, so the tree must not be read or modified by anyone else during the traversal:

```python
def morris_inorder(root):
    current = root
    while current:
        if current.left is None:
            visit(current)
            current = current.right
        else:
            # Find inorder predecessor (rightmost in left subtree)
            pre = current.left
            while pre.right and pre.right != current:
                pre = pre.right

            if pre.right is None:
                pre.right = current  # Create thread
                current = current.left
            else:
                pre.right = None     # Remove thread
                visit(current)
                current = current.right
```

## 6.7 Expression Trees

Binary expression trees represent arithmetic expressions:

```
Expression: (3 + 4) * (2 - 1)

        *
       / \
      +   -
     / \ / \
    3  4 2  1

Preorder (prefix):    * + 3 4 - 2 1
Inorder (infix):      3 + 4 * 2 - 1  (needs parentheses for correctness)
Postorder (postfix):  3 4 + 2 1 - *
```

## 6.8 Binary Space Partitioning Trees

BSP trees recursively divide space with hyperplanes:

```
        │                    │
   ─────┼─────        ───────┼──────
        │    partition       │    partition
   ─────┼─────        ───────┼──────
        │                    │
```

Used in:
- 3D graphics (visibility determination)
- Ray tracing
- Collision detection
- CAD systems
- Approximate nearest-neighbor search over embeddings: Annoy, Spotify's library, builds a forest of random-projection trees, each a BSP tree that splits embedding space with a hyperplane at every node. A query descends each tree to a leaf region and compares only the vectors found there (see [Chapter 33: Vector Indexes](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md))

## 6.9 Historical Context

Trees as mathematical structures predate computers. Graph theory, including trees, was studied in the 19th century by Kirchhoff, Cayley, and others. Arthur Cayley (1857) counted rooted trees while studying differential operators. In 1889 he published what we now call "Cayley's formula": there are n^(n-2) labeled trees on n nodes (Borchardt had proved it in 1860).

The binary tree became central to computer science through:
- Syntax trees in compilers (1950s)
- Binary search trees (around 1960, discovered independently by Windley, by Booth and Colin, and by Hibbard, who published deletion in 1962)
- Balanced tree variants (AVL trees 1962; symmetric binary B-trees 1972, renamed red-black trees in 1978)
- B-trees for databases (1970)

---

## Where this connects

- [Chapter 7: Binary Search Trees](ch07-binary-search-trees.md). Adding an ordering invariant to the tree
- [Chapter 20: Data Structure Design Patterns](../volume-3/ch20-data-structure-design-patterns.md). The composite and iterator patterns these traversals exemplify
