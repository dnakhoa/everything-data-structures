# Chapter 7: Binary Search Trees

## 7.1 The BST Property

A Binary Search Tree maintains elements in sorted order:

```
For every node:
    - All nodes in left subtree have keys < node's key
    - All nodes in right subtree have keys > node's key

Example:
            8
           / \
          3   10
         / \    \
        1   6    14
           / \   /
          4   7 13

Inorder traversal: 1, 3, 4, 6, 7, 8, 10, 13, 14 (sorted!)
```

## 7.2 BST Operations

### Search

```python
def bst_search(node, key):
    if node is None or node.key == key:
        return node
    if key < node.key:
        return bst_search(node.left, key)
    return bst_search(node.right, key)
```

Time: O(h) where h is height. Worst case O(n) for degenerate tree.

### Insertion

```python
def bst_insert(root, key):
    if root is None:
        return TreeNode(key)
    if key < root.key:
        root.left = bst_insert(root.left, key)
    elif key > root.key:
        root.right = bst_insert(root.right, key)
    # Equal key: already present, so leave the tree unchanged
    return root
```

Insert as leaf; find position by following search path. Ignoring equal keys keeps the strict invariant of Section 7.1. A multiset can instead store a count in each node.

### Deletion

Three cases:
1. **Leaf node**: Simply remove
2. **One child**: Replace node with its child
3. **Two children**: Replace with inorder successor (minimum in right subtree) or inorder predecessor (maximum in left subtree), then delete that successor/predecessor

```python
def bst_delete(node, key):
    if node is None: return None

    if key < node.key:
        node.left = bst_delete(node.left, key)
    elif key > node.key:
        node.right = bst_delete(node.right, key)
    else:  # Found the node to delete
        if node.left is None: return node.right
        if node.right is None: return node.left

        # Node has two children
        successor = min_value(node.right)
        node.key = successor.key
        node.right = bst_delete(node.right, successor.key)

    return node
```

### Minimum and Maximum

```python
def min_value(node):
    current = node
    while current.left:
        current = current.left
    return current

def max_value(node):
    current = node
    while current.right:
        current = current.right
    return current
```

### Successor and Predecessor

The inorder successor of key k is the smallest key greater than k. Walk down from the root: whenever k is smaller than the current key, that node is a candidate successor and the answer can only be it or something in its left subtree; otherwise go right. No parent pointers are needed.

```python
def successor(root, key):
    best = None
    node = root
    while node:
        if key < node.key:
            best = node          # Candidate; look for a smaller one on the left
            node = node.left
        else:
            node = node.right
    return best                  # None if key is the maximum
```

Predecessor is the mirror image. Both take O(h). The same walk with `<=` in place of `<` gives *ceiling* (smallest key ≥ k), and its mirror gives *floor*.

### Range Queries

Reporting every key in [lo, hi] is an inorder traversal that skips subtrees which cannot contain an answer:

```python
def range_query(node, lo, hi, out):
    if node is None:
        return
    if lo < node.key:
        range_query(node.left, lo, hi, out)
    if lo <= node.key <= hi:
        out.append(node.key)
    if node.key < hi:
        range_query(node.right, lo, hi, out)
```

This runs in O(h + k) for k reported keys, and the output comes out sorted. Ordered range queries are the main reason to choose a search tree over a hash table.

### Order Statistics

Store in each node the size of its subtree (`size = 1 + size(left) + size(right)`, kept up to date on every insert, delete and rotation). Then the k-th smallest key, and the rank of a key, take O(h):

```python
def size(node):
    return node.size if node else 0

def select(node, k):
    # Return the k-th smallest key, with k counted from 0
    while node:
        left = size(node.left)
        if k < left:
            node = node.left
        elif k == left:
            return node.key
        else:
            k -= left + 1
            node = node.right
    return None
```

Rank is the same walk in reverse: add `size(left) + 1` every time the search goes right. On a balanced tree (Chapter 8) both are O(log n), which a hash table cannot offer at all.

## 7.3 BST Complexity Analysis

| Operation | Average | Worst Case |
|-----------|---------|------------|
| Search | O(log n) | O(n) |
| Insert | O(log n) | O(n) |
| Delete | O(log n) | O(n) |
| Min/Max | O(log n) | O(n) |
| Successor/Predecessor | O(log n) | O(n) |
| Traversal | O(n) | O(n) |

**Average case** assumes keys inserted in random order. The average node depth is then about 2 ln n ≈ 1.39 log₂ n, and the expected height is Θ(log n), about 4.31 ln n (Devroye, 1986): somewhat worse than a perfectly balanced tree, but still logarithmic.

**Worst case** occurs when keys are inserted in sorted order:
```
Inserting: 1, 2, 3, 4, 5

     1
      \
       2
        \
         3
          \
           4
            \
             5

Height = n − 1 (counting edges, as in Chapter 6), operations = O(n)
```

## 7.4 Self-Balancing BSTs

Self-balancing trees maintain height O(log n) regardless of insertion order.

### Height-Balance Definitions

Different balancing criteria define different tree families:

| Tree Type | Balance Criterion |
|-----------|------------------|
| AVL | \|height(left) - height(right)\| ≤ 1 at every node |
| Red-Black | Black-height balanced, no consecutive reds |
| Splay | No explicit criterion, amortized O(log n) |
| Weight-balanced | Size of subtrees within factor |

## 7.5 Threaded Binary Trees

Threaded trees store threads (pointers) to inorder predecessor/successor instead of null pointers:

```c
struct ThreadedNode {
    element_type data;
    struct ThreadedNode *left;
    struct ThreadedNode *right;
    int left_thread;  // true if left points to inorder predecessor
    int right_thread; // true if right points to inorder successor
};
```

```
Threaded Tree:
         4
        / \
       2   6
      /     \
     1       8

Threads (null pointers reused):
     1.right → 2   (successor)
     2.right → 4   (successor)
     6.left  → 4   (predecessor)
     8.left  → 6   (predecessor)
To find a successor, follow a right thread directly, or follow a
real right child and then left children to the leftmost node.
Starting at 1, this visits 1, 2, 4, 6, 8 without a stack.
```

Advantage: O(1) space for traversal (no stack)
Disadvantage: More complex insert/delete

## 7.6 BST Variants

### Treaps (BST + Heap)

Combine BST property with random heap priorities:

```
Treap example (priorities in parentheses, smaller = higher):
            (10)8
           /     \
      (30)3      (40)10
        /   \        \
    (50)1   (60)6   (70)14
```

The BST property holds on keys; the min-heap property holds on priorities (every parent's priority is smaller than its children's). Random priorities ensure expected O(log n) height.

### Skip Lists as BST Alternative

Skip lists can be viewed as a probabilistic alternative to BSTs, with similar complexity but simpler implementation.

### AA-Trees

Simplified red-black tree that only allows right children to be red (Andersson, 1993):
- Similar to 2-3 tree representation
- Simpler delete (far fewer cases than a red-black tree)
- O(log n) guaranteed

## 7.7 Applications of BSTs

- **Ordered maps**: C++ `std::map` and Java `TreeMap`, both red-black trees in the common implementations (Python's built-in dict is a hash table and has no ordered-map counterpart in the standard library)
- **Ordered sets**: C++ `std::set`, Java `TreeSet`
- **Database indexes**: B+ trees, the multiway generalization of BSTs (Chapter 10)
- **Priority queues**: Can implement with additional min-pointer

## 7.8 Choosing BST vs Alternatives

**Use BST When:**
- Need ordered iteration
- Range queries needed
- Insert/delete balance with search
- Can tolerate O(n) worst case (or using balanced variant)

**Use Hash Table When:**
- Only point queries needed
- Insert/delete heavy
- Can tolerate hash collisions

---

## Where this connects

- [Chapter 8: Self-Balancing Trees](ch08-self-balancing-trees.md). What to do when this degrades to a linked list
- [Chapter 17: Persistent Data Structures](../volume-3/ch17-persistent-data-structures.md). Making a BST persistent, so old versions survive updates
