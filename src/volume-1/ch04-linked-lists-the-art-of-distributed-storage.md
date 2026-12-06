# Chapter 4: Linked Lists: The Art of Distributed Storage

## 4.1 The Linked List Philosophy

Where arrays store elements contiguously, linked lists store elements anywhere in memory, connecting them via pointers. This distribution enables efficient insertion and deletion at arbitrary positions, at the cost of no direct indexing.

The fundamental trade-off:
- Array: Fast access, slow modification
- Linked list: Slow access (must traverse), fast modification

## 4.2 Singly Linked Lists

Each node contains data and a pointer to the next node:

```c
struct Node {
    element_type data;
    struct Node *next;
};
```

```
HEAD                                                            NULL
 │                                                               │
 ▼                                                               ▼
┌────────┬───────┐    ┌────────┬───────┐    ┌────────┬───────┐    ┌────────┬───────┐
│ Data: A│ Next: ──────→│ Data: B│ Next: ──────→│ Data: C│ Next: ──────→│ Data: D│ Next: │
│       │       │    │       │       │    │       │       │    │       │       │
└────────┴───────┘    └────────┴───────┘    └────────┴───────┘    └────────┴───────┘
```

### Core Operations

**Insertion at Head:**
```c
void insert_head(Node **head_ref, element_type data) {
    Node *new_node = malloc(sizeof(Node));
    new_node->data = data;
    new_node->next = *head_ref;
    *head_ref = new_node;
}
```
Time: O(1)

**Insertion at Position:**
```c
void insert_after(Node *prev_node, element_type data) {
    if (prev_node == NULL) return;
    Node *new_node = malloc(sizeof(Node));
    new_node->data = data;
    new_node->next = prev_node->next;
    prev_node->next = new_node;
}
```
Time: O(1) given position, O(n) to find position

**Deletion:**
```c
void delete_node(Node **head_ref, element_type key) {
    Node *temp = *head_ref;
    Node *prev = NULL;

    if (temp != NULL && temp->data == key) {
        *head_ref = temp->next;
        free(temp);
        return;
    }

    while (temp != NULL && temp->data != key) {
        prev = temp;
        temp = temp->next;
    }

    if (temp == NULL) return;
    prev->next = temp->next;
    free(temp);
}
```
Time: O(n) worst case to find, O(1) to delete

**Search:**
```c
Node* search(Node *head, element_type key) {
    Node *current = head;
    while (current != NULL) {
        if (current->data == key) return current;
        current = current->next;
    }
    return NULL;
}
```
Time: O(n)

### In-Place Reversal

Reversing a singly linked list needs no extra memory: walk the list once and flip each `next` pointer to point backwards. Three pointers are enough, because you must save the rest of the list before overwriting the link to it.

```c
Node* reverse(Node *head) {
    Node *prev = NULL;
    Node *current = head;
    while (current != NULL) {
        Node *next = current->next;  // Save the rest of the list
        current->next = prev;        // Flip the link
        prev = current;
        current = next;
    }
    return prev;  // The old tail is the new head
}
```
Time: O(n). Space: O(1).

### Cycle Detection (Floyd's Tortoise and Hare)

A corrupted or deliberately circular list never reaches NULL, so a naive traversal loops forever. Floyd's algorithm detects a cycle in O(n) time and O(1) space by moving two pointers at different speeds: if there is a cycle, the fast pointer eventually laps the slow one inside it.

```c
int has_cycle(Node *head) {
    Node *slow = head, *fast = head;
    while (fast != NULL && fast->next != NULL) {
        slow = slow->next;          // One step
        fast = fast->next->next;    // Two steps
        if (slow == fast) return 1;
    }
    return 0;  // Fast pointer hit the end: no cycle
}
```

To find where the cycle starts, reset one pointer to `head` after they meet and advance both one step at a time; they meet again at the first node of the cycle. The same two-speed idea finds the middle of a list in one pass: when the fast pointer reaches the end, the slow pointer is at the middle.

## 4.3 Doubly Linked Lists

Each node contains data, a pointer to the next node, and a pointer to the previous node:

```c
struct DNode {
    element_type data;
    struct DNode *next;
    struct DNode *prev;
};
```

```
 NULL                                                           NULL
  │                                                             │
  │     ┌────────┬────────┬───────┐    ┌────────┬────────┬───────┐
  │     │  Prev  │  Data  │  Next │    │  Prev  │  Data  │  Next │
  └────→│  NULL  │   A    │   ────┼───→│   ────┤   B    │   ────┼───→ NULL
        └────────┴────────┴───────┘    └────────┴────────┴───────┘
```

### Advantages Over Singly Linked Lists

- Traversal in both directions
- O(1) deletion given a node pointer (no need to find previous)
- O(1) insertion before a given node
- Better for implementing deques

### Implementation

**Deletion (given node pointer):**
```cpp
void delete_node(DNode **head, DNode *node) {
    if (node->prev != NULL)
        node->prev->next = node->next;
    else
        *head = node->next;  // Was head

    if (node->next != NULL)
        node->next->prev = node->prev;

    free(node);
}
```

**Insertion Before:**
```cpp
void insert_before(DNode **head, DNode *next_node, element_type data) {
    DNode *new_node = malloc(sizeof(DNode));
    new_node->data = data;
    new_node->next = next_node;
    new_node->prev = next_node->prev;

    if (next_node->prev != NULL)
        next_node->prev->next = new_node;
    else
        *head = new_node;  // Was head

    next_node->prev = new_node;
}
```

## 4.4 Circular Linked Lists

The last node's next pointer points back to the first node (or for doubly, the first node's prev points to the last).

```
Circular Singly:
┌────────┬───────┐    ┌────────┬───────┐    ┌────────┬───────┐
│ Data: A│ Next: ────┼─→│ Data: B│ Next: ────┼─→│ Data: C│ Next: ────┐
│       │       │    │       │       │    │       │       │    │
└────────┴───────┘    └────────┴───────┘    └────────┴───────┘    │
    ↑                                                              │
    └──────────────────────────────────────────────────────────────┘

Circular Doubly (no NULL anywhere):
      ┌──────────────── B.next points to A ─────────────────┐
      ▼                                                      │
┌────────┬────────┬───────┐     ┌────────┬────────┬───────┐ │
│  Prev  │  Data  │  Next │ ──→ │  Prev  │  Data  │  Next │─┘
│   ●    │   A    │       │ ←── │        │   B    │       │
└───┼────┴────────┴───────┘     └────────┴────────┴───────┘
    │                                ▲
    └──────── A.prev points to B ────┘
```

### Applications

**Round-Robin Scheduling**: Each process gets a turn in a fixed cycle
**Music Playlists**: Seamless looping
**Turn Order in Games**: The next player is always `current->next`
**Josephus Problem**: Repeatedly removing every k-th element from a ring

## 4.5 The Sentinel's Guard

Sentinel nodes (dummy nodes) simplify boundary conditions by eliminating null checks:

Compare deleting by key with and without a dummy head node. Without a sentinel, the first node needs its own branch because it has no predecessor (see `delete_node` in Section 4.2). With a sentinel, every real node has a predecessor, so one loop handles every case:

```c
// With a head sentinel: dummy.next is the first real node
void delete_key(Node *dummy, element_type key) {
    Node *prev = dummy;
    while (prev->next != NULL && prev->next->data != key)
        prev = prev->next;
    if (prev->next == NULL) return;   // Not found
    Node *victim = prev->next;
    prev->next = victim->next;        // Works even if victim was the first node
    free(victim);
}
```

The same holds for insertion: inserting at the front is just `insert_after(dummy, x)`, and no function ever needs a `Node **head` parameter, because the sentinel itself never changes.

Common sentinel patterns:
- **Head sentinel**: Dummy node before first real element
- **Tail sentinel**: Dummy node after last real element
- **Both**: Simplifies all operations to "insert after/before"

## 4.6 XOR Linked Lists

XOR linked lists store only the XOR of consecutive node addresses, saving space:

```c
struct XorNode {
    element_type data;
    uintptr_t npx;  // XOR of previous and next pointers
};
```

The trick: to traverse, you need the previous node's address to XOR with npx to get the next node's address.

**Traversal:**
```c
XorNode* prev = NULL;
XorNode* current = head;
XorNode* next;

while (current != NULL) {
    printf("%d ", current->data);
    next = (XorNode*)((uintptr_t)prev ^ current->npx);
    prev = current;
    current = next;
}
```

**Advantages**: 50% space reduction for pointers. Traversal still works in both directions: start from the tail with prev = NULL and the same loop walks backwards.
**Disadvantages**: A node pointer alone is not enough to delete or insert next to a node, because you also need one neighbor's address to decode npx. Garbage collectors and pointer-checking tools cannot see the hidden pointers, and debugging is harder.

## 4.7 Unrolled Linked Lists

Each node contains multiple elements in a small array:

```
┌────────┬───────┐    ┌────────┬───────┐
│ 3 │ A │ B │ C │ ──┼─→│ 2 │ D │ E │ ──┼─→ NULL
│ elements│       │    │ elements│       │
└────────┴───────┘    └────────┴───────┘
```

**Advantages:**
- Better cache locality (multiple elements per node)
- Less pointer overhead
- Faster iteration
- Cheap insertion once the position is found: with node capacity B, locating a position costs O(n/B) node hops, and inserting shifts at most B elements within one node (splitting it if full)

**Used in**: Redis lists, whose quicklist encoding (since Redis 3.2) is a doubly linked list of compact array nodes (listpacks since Redis 7.0)

## 4.8 Performance Characteristics

| Operation | Singly | Doubly | Circular | Unrolled |
|-----------|--------|--------|----------|----------|
| Insert at Head | O(1) | O(1) | O(1) | O(1)* |
| Insert at Tail | O(1)* | O(1)* | O(1) | O(1)* |
| Delete at Head | O(1) | O(1) | O(1) | O(1)* |
| Delete at Tail | O(n) | O(1)* | O(n) singly, O(1) doubly | O(1)* |
| Delete at Position | O(n) | O(n)* | O(n) | O(n)* |
| Search | O(n) | O(n) | O(n) | O(n) |
| Memory Overhead | Low | Medium | Low | Low-Medium |
| Cache Efficiency | Poor | Poor | Poor | Better |

*With tail pointer or other augmentation

## 4.9 When to Use Linked Lists

**Use Linked Lists When:**
- Frequent insertions/deletions at arbitrary positions
- Size is unknown or highly variable
- Memory is fragmented
- No random access needed
- Implementing other structures (stacks, queues)

**Avoid Linked Lists When:**
- Frequent random access (use arrays)
- Cache performance matters (use arrays or unrolled)
- Memory overhead is a concern (pointers take space)
- Simple iteration is the primary operation (vectors are faster)

## 4.10 Real-World Applications

**Operating Systems**:
- Process scheduling queues
- Memory allocation (free lists)
- File system directory entries
- Driver device queues

**Databases**:
- B-tree leaf nodes (doubly linked for range scans)
- Transaction logs
- Lock chains

**Compilers**:
- Symbol tables (hash table + linked list chaining)
- Abstract syntax trees (child lists)

**Applications**:
- Music playlists (doubly linked for bidirectional navigation)
- Browser history (back/forward buttons)
- Undo/redo functionality
- Text buffer implementation (lines as linked list)
- LRU caches: a hash map from key to node plus a doubly linked list in recency order. A hit unlinks the node and moves it to the front in O(1); eviction removes the tail in O(1)

**AI Systems**:
- LLM inference servers reuse cached attention state (KV-cache blocks) across requests that share a prompt prefix and evict blocks in least-recently-used order. vLLM keeps its free blocks in a doubly linked queue for exactly this reason: a block that gets reused can be unlinked from the middle in O(1) (see [Chapter 37: Inside the Model Server](../volume-6/ch37-inside-the-model-server.md))

## 4.11 Historical Context

The linked list was invented by Allen Newell, Cliff Shaw, and Herbert A. Simon at RAND Corporation in 1956, as part of the development of the Information Processing Language (IPL), the first AI programming language.

John McCarthy made linked lists the fundamental data structure of LISP (1958). Its car and cdr operations are named after fields of an IBM 704 word: "Contents of the Address part of Register" and "Contents of the Decrement part of Register".

The doubly linked list emerged later as programmers recognized the need for bidirectional traversal.

---

## Where this connects

- [Chapter 3: Arrays: The Foundation of Contiguous Storage](ch03-arrays-the-foundation-of-contiguous-storage.md). The contiguous alternative, and when it wins
- [Chapter 18: Concurrent Data Structures](../volume-3/ch18-concurrent-data-structures.md). Why lock-free versions of these structures are hard
