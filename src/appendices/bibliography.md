# Bibliography and Further Reading

## Classic Textbooks

1. Knuth, D. E. (1997). *The Art of Computer Programming, Volume 1: Fundamental Algorithms* (3rd ed.). Addison-Wesley.

2. Knuth, D. E. (1998). *The Art of Computer Programming, Volume 3: Sorting and Searching* (2nd ed.). Addison-Wesley.

3. Cormen, T. H., Leiserson, C. E., Rivest, R. L., & Stein, C. (2022). *Introduction to Algorithms* (4th ed.). MIT Press.

4. Sedgewick, R., & Wayne, K. (2011). *Algorithms* (4th ed.). Addison-Wesley.

5. Okasaki, C. (1998). *Purely Functional Data Structures*. Cambridge University Press.

6. Tarjan, R. E. (1983). *Data Structures and Network Algorithms*. SIAM.

7. Morin, P. (2013). *Open Data Structures*. Athabasca University Press. Freely available at [opendatastructures.org](https://opendatastructures.org).

## By Level

| Book | Author | Level |
|------|--------|-------|
| Open Data Structures | Morin | Introductory (free) |
| Algorithms (4th ed.) | Sedgewick & Wayne | Introductory |
| Introduction to Algorithms | CLRS | Foundational |
| Guide to Competitive Programming | Laaksonen | Intermediate |
| Competitive Programmer's Handbook | Laaksonen | Intermediate (free) |
| Competitive Programming 4 | Halim & Halim | Intermediate |
| The Art of Computer Programming, Vol. 4A | Knuth | Advanced |
| Compact Data Structures | Navarro | Research |
| Purely Functional Data Structures | Okasaki | Research |
| The Art of Multiprocessor Programming | Herlihy & Shavit | Research (concurrency) |

## Foundational Papers

**Trees and search structures**

- Adelson-Velsky, G., & Landis, E. (1962). An algorithm for the organization of information. *Soviet Mathematics Doklady*, 3, 1259–1263. *(AVL trees)*
- Bayer, R., & McCreight, E. (1972). Organization and maintenance of large ordered indexes. *Acta Informatica*, 1(3), 173–189. *(B-trees)*
- Guibas, L. J., & Sedgewick, R. (1978). A dichromatic framework for balanced trees. *FOCS*. *(Red-black trees)*
- Sleator, D. D., & Tarjan, R. E. (1985). Self-adjusting binary search trees. *Journal of the ACM*, 32(3), 652–686. *(Splay trees)*
- Pugh, W. (1990). Skip lists: A probabilistic alternative to balanced trees. *Communications of the ACM*, 33(6), 668–676.
- Seidel, R., & Aragon, C. R. (1996). Randomized search trees. *Algorithmica*, 16(4/5), 464–497. *(Treaps)*

**Heaps and priority queues**

- Williams, J. W. J. (1964). Algorithm 232: Heapsort. *Communications of the ACM*, 7(6), 347–348.
- Fredman, M. L., & Tarjan, R. E. (1987). Fibonacci heaps and their uses in improved network optimization algorithms. *Journal of the ACM*, 34(3), 596–615.
- Fredman, M. L., Sedgewick, R., Sleator, D. D., & Tarjan, R. E. (1986). The pairing heap. *Algorithmica*, 1(1), 111–129.

**Hashing and probabilistic structures**

- Bloom, B. H. (1970). Space/time trade-offs in hash coding with allowable errors. *Communications of the ACM*, 13(7), 422–426.
- Carter, J. L., & Wegman, M. N. (1979). Universal classes of hash functions. *JCSS*, 18(2), 143–154.
- Pagh, R., & Rodler, F. F. (2004). Cuckoo hashing. *Journal of Algorithms*, 51(2), 122–144.
- Cormode, G., & Muthukrishnan, S. (2005). An improved data stream summary: The count-min sketch. *Journal of Algorithms*, 55(1), 58–75.
- Flajolet, P., Fusy, É., Gandouet, O., & Meunier, F. (2007). HyperLogLog: The analysis of a near-optimal cardinality estimation algorithm. *AOFA*.

**Spatial structures**

- Finkel, R. A., & Bentley, J. L. (1974). Quad trees: A data structure for retrieval on composite keys. *Acta Informatica*, 4(1), 1–9.
- Bentley, J. L. (1975). Multidimensional binary search trees used for associative searching. *Communications of the ACM*, 18(9), 509–517. *(KD-trees)*
- Guttman, A. (1984). R-trees: A dynamic index structure for spatial searching. *SIGMOD*.

**Persistence and functional structures**

- Driscoll, J. R., Sarnak, N., Sleator, D. D., & Tarjan, R. E. (1986). Making data structures persistent. *STOC*.
- Okasaki, C. (1996). *Purely Functional Data Structures* (PhD thesis). Carnegie Mellon University.
- Bagwell, P. (2001). Ideal hash trees. *EPFL Technical Report*. *(HAMTs)*

**Concurrency**

- Lamport, L. (1979). How to make a multiprocessor computer that correctly executes multiprocess programs. *IEEE Transactions on Computers*, C-28(9), 690–691.
- Herlihy, M., & Wing, J. (1990). Linearizability: A correctness condition for concurrent objects. *TOPLAS*, 12(3), 463–492.
- Herlihy, M. (1991). Wait-free synchronization. *TOPLAS*, 13(1), 124–149.
- Michael, M. M., & Scott, M. L. (1996). Simple, fast, and practical non-blocking and blocking concurrent queue algorithms. *PODC*.
- Michael, M. M. (2004). Hazard pointers: Safe memory reclamation for lock-free objects. *IEEE TPDS*, 15(6), 491–504.

**External memory and cache-obliviousness**

- Aggarwal, A., & Vitter, J. S. (1988). The input/output complexity of sorting and related problems. *Communications of the ACM*, 31(9), 1116–1127.
- Frigo, M., Leiserson, C. E., Prokop, H., & Ramachandran, S. (1999). Cache-oblivious algorithms. *FOCS*.
- O'Neil, P., Cheng, E., Gawlick, D., & O'Neil, E. (1996). The log-structured merge-tree (LSM-tree). *Acta Informatica*, 33(4), 351–385.

**Succinct and compressed structures**

- Jacobson, G. (1989). Space-efficient static trees and graphs. *FOCS*.
- Munro, J. I., & Raman, V. (1997). Succinct representation of balanced parentheses, static trees and planar graphs. *FOCS*.
- Ferragina, P., & Manzini, G. (2000). Opportunistic data structures with applications. *FOCS*. *(FM-index)*
- Raman, R., Raman, V., & Rao, S. S. (2002). Succinct indexable dictionaries. *SODA*.
- Grossi, R., Gupta, A., & Vitter, J. S. (2003). High-order entropy-compressed text indexes. *SODA*. *(Wavelet trees)*

**Distributed structures**

- Karger, D., et al. (1997). Consistent hashing and random trees. *STOC*.
- Stoica, I., et al. (2001). Chord: A scalable peer-to-peer lookup service. *SIGCOMM*.
- Maymounkov, P., & Mazières, D. (2002). Kademlia: A peer-to-peer information system based on the XOR metric. *IPTPS*.
- DeCandia, G., et al. (2007). Dynamo: Amazon's highly available key-value store. *SOSP*.
- Shapiro, M., Preguiça, N., Baquero, C., & Zawirski, M. (2011). Conflict-free replicated data types. *SSS*.
- Corbett, J. C., et al. (2012). Spanner: Google's globally-distributed database. *OSDI*.
- Kleppmann, M., & Beresford, A. R. (2017). A conflict-free replicated JSON datatype. *IEEE TPDS*, 28(10), 2733–2746.
- Mirrokni, V., Thorup, M., & Zadimoghaddam, M. (2018). Consistent hashing with bounded loads. *SODA*.
- Thaler, D. G., & Ravishankar, C. V. (1998). Using name-based mappings to increase hit rates. *IEEE/ACM Transactions on Networking*, 6(1), 1–14. *(Rendezvous hashing)*

**Consensus, time, and consistency**

- Lamport, L. (1978). Time, clocks, and the ordering of events in a distributed system. *Communications of the ACM*, 21(7), 558–565.
- Fischer, M. J., Lynch, N. A., & Paterson, M. S. (1985). Impossibility of distributed consensus with one faulty process. *Journal of the ACM*, 32(2), 374–382.
- Chandy, K. M., & Lamport, L. (1985). Distributed snapshots: Determining global states of distributed systems. *ACM Transactions on Computer Systems*, 3(1), 63–75.
- Lamport, L. (1998). The part-time parliament. *ACM Transactions on Computer Systems*, 16(2), 133–169. *(Paxos)*
- Gilbert, S., & Lynch, N. (2002). Brewer's conjecture and the feasibility of consistent, available, partition-tolerant web services. *ACM SIGACT News*, 33(2), 51–59.
- Abadi, D. (2012). Consistency tradeoffs in modern distributed database system design. *IEEE Computer*, 45(2), 37–42. *(PACELC)*
- Ongaro, D., & Ousterhout, J. (2014). In search of an understandable consensus algorithm. *USENIX ATC*. *(Raft)*
- Kulkarni, S. S., Demirbas, M., Madappa, D., Avva, B., & Leone, M. (2014). Logical physical clocks. *OPODIS*. *(Hybrid logical clocks)*

**Systems**

- Kreps, J., Narkhede, N., & Rao, J. (2011). Kafka: A distributed messaging system for log processing. *NetDB Workshop*.
- Bacon, D. F., et al. (2017). Spanner: Becoming a SQL system. *SIGMOD*.
- Armbrust, M., et al. (2020). Delta Lake: High-performance ACID table storage over cloud object stores. *PVLDB*, 13(12), 3411–3424.
- Elhemali, M., et al. (2022). Amazon DynamoDB: A scalable, predictably performant, and fully managed NoSQL database service. *USENIX ATC*.

**Networking, load balancing, and measurement**

- Azar, Y., Broder, A. Z., Karlin, A. R., & Upfal, E. (1994). Balanced allocations. *STOC*. *(Power of two choices)*
- Nilsson, S., & Karlsson, G. (1999). IP-address lookup using LC-tries. *IEEE Journal on Selected Areas in Communications*, 17(6), 1083–1092.
- Mitzenmacher, M. (2001). The power of two choices in randomized load balancing. *IEEE Transactions on Parallel and Distributed Systems*, 12(10), 1094–1104.
- Das, A., Gupta, I., & Motivala, A. (2002). SWIM: Scalable weakly-consistent infection-style process group membership protocol. *DSN*.
- Metwally, A., Agrawal, D., & El Abbadi, A. (2005). Efficient computation of frequent and top-k elements in data streams. *ICDT*. *(Space-Saving)*
- Vattani, A., Chierichetti, F., & Lowenstein, K. (2015). Optimal probabilistic cache stampede prevention. *PVLDB*, 8(8), 886–897.
- Eisenbud, D. E., et al. (2016). Maglev: A fast and reliable software network load balancer. *NSDI*.

**Graph algorithms**

- Holm, J., de Lichtenberg, K., & Thorup, M. (2001). Poly-logarithmic deterministic fully-dynamic algorithms for connectivity, minimum spanning tree, 2-edge, and biconnectivity. *Journal of the ACM*, 48(4), 723–760.

**Learned and emerging**

- Kraska, T., Beutel, A., Chi, E. H., Dean, J., & Polyzotis, N. (2018). The case for learned index structures. *SIGMOD*.
- Ferragina, P., & Vinciguerra, G. (2020). The PGM-index. *VLDB*, 13(8), 1162–1175.

**Caching, streaming and scheduling**

- Lamping, J., & Veach, E. (2014). A fast, minimal memory, consistent hash algorithm. *arXiv:1406.2294*.
- Masson, C., Rim, J. E., & Lee, H. K. (2019). DDSketch: A fast and fully-mergeable quantile sketch with relative-error guarantees. *Proceedings of the VLDB Endowment*, 12(12), 2195–2205.
- Varghese, G., & Lauck, T. (1987). Hashed and hierarchical timing wheels: Data structures for the efficient implementation of a timer facility. *Proceedings of SOSP '87*, 25–38.
- Yang, J., Zhang, Y., Qiu, Z., Yue, Y., & Rashmi, K. V. (2023). FIFO queues are all you need for cache eviction. *Proceedings of SOSP '23*.
- Zhang, Y., Yang, J., Yue, Y., Vigfusson, Y., & Rashmi, K. V. (2024). SIEVE is simpler than LRU: An efficient turn-key eviction algorithm for web caches. *Proceedings of NSDI '24*.
- Athanassoulis, M., et al. (2016). Designing access methods: The RUM conjecture. *Proceedings of EDBT 2016*.

## AI Systems (Volume VI)

**Vector search**

- Jégou, H., Douze, M., & Schmid, C. (2011). Product quantization for nearest neighbor search. *IEEE TPAMI*, 33(1), 117–128.
- Johnson, J., Douze, M., & Jégou, H. (2019). Billion-scale similarity search with GPUs. *IEEE Transactions on Big Data*. Preprint arXiv:1702.08734 (2017). *(FAISS)*
- Gao, J., & Long, C. (2024). RaBitQ: Quantizing high-dimensional vectors with a theoretical error bound for approximate nearest neighbor search. *SIGMOD*.
- Subramanya, S. J., et al. (2019). DiskANN: Fast accurate billion-point nearest neighbor search on a single node. *NeurIPS*.
- Malkov, Y. A., & Yashunin, D. A. (2020). Efficient and robust approximate nearest neighbor search using hierarchical navigable small world graphs. *IEEE TPAMI*, 42(4), 824–836. Preprint arXiv:1603.09320 (2016). *(HNSW)*

**Retrieval and knowledge graphs**

- Weiss, C., Karras, P., & Bernstein, A. (2008). Hexastore: Sextuple indexing for semantic web data management. *PVLDB*, 1(1), 1008–1019.
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *SIGIR*.
- Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *NeurIPS*.
- Edge, D., et al. (2024). From local to global: A graph RAG approach to query-focused summarization. *arXiv:2404.16130*. *(GraphRAG)*
- Khattab, O., & Zaharia, M. (2020). ColBERT: Efficient and effective passage search via contextualized late interaction over BERT. *SIGIR*.
- Santhanam, K., et al. (2022). ColBERTv2: Effective and efficient retrieval via lightweight late interaction. *NAACL*.

**Agent memory**

- Park, J. S., et al. (2023). Generative agents: Interactive simulacra of human behavior. *UIST*.
- Packer, C., et al. (2023). MemGPT: Towards LLMs as operating systems. *arXiv:2310.08560*.

**Model serving**

- Sennrich, R., Haddow, B., & Birch, A. (2016). Neural machine translation of rare words with subword units. *ACL*. *(BPE)*
- Yu, G.-I., et al. (2022). Orca: A distributed serving system for transformer-based generative models. *OSDI*. *(Continuous batching)*
- Kwon, W., et al. (2023). Efficient memory management for large language model serving with PagedAttention. *SOSP*.
- DeepSeek-AI. (2024). DeepSeek-V2: A strong, economical, and efficient mixture-of-experts language model. *arXiv:2405.04434*. *(multi-head latent attention)*
- Patel, P., et al. (2024). Splitwise: Efficient generative LLM inference using phase splitting. *ISCA*.
- Zhong, Y., et al. (2024). DistServe: Disaggregating prefill and decoding for goodput-optimized large language model serving. *OSDI*.
- Qin, R., et al. (2025). Mooncake: Trading more storage for less computation. A KVCache-centric architecture for serving LLM chatbot. *FAST*.
- Leviathan, Y., Kalman, M., & Matias, Y. (2023). Fast inference from transformers via speculative decoding. *ICML*.
- Zheng, L., et al. (2024). SGLang: Efficient execution of structured language model programs. *NeurIPS*. *(RadixAttention prefix caching)*

**The model as a data structure**

- Hopfield, J. J. (1982). Neural networks and physical systems with emergent collective computational abilities. *PNAS*, 79(8), 2554–2558.
- Brants, T., Popat, A. C., Xu, P., Och, F. J., & Dean, J. (2007). Large language models in machine translation. *EMNLP-CoNLL*.
- Kaplan, J., et al. (2020). Scaling laws for neural language models. *arXiv:2001.08361*.
- Geva, M., Schuster, R., Berant, J., & Levy, O. (2021). Transformer feed-forward layers are key-value memories. *EMNLP*.
- Carlini, N., et al. (2021). Extracting training data from large language models. *USENIX Security*.
- Bourtoule, L., et al. (2021). Machine unlearning. *IEEE Symposium on Security and Privacy*. *(SISA)*
- Hu, E. J., et al. (2022). LoRA: Low-rank adaptation of large language models. *ICLR*.
- Dettmers, T., Lewis, M., Belkada, Y., & Zettlemoyer, L. (2022). LLM.int8(): 8-bit matrix multiplication for transformers at scale. *NeurIPS*.
- Meng, K., Bau, D., Andonian, A., & Belinkov, Y. (2022). Locating and editing factual associations in GPT. *NeurIPS*. *(ROME)*
- Ouyang, L., et al. (2022). Training language models to follow instructions with human feedback. *NeurIPS*. *(InstructGPT)*
- Frantar, E., Ashkboos, S., Hoefler, T., & Alistarh, D. (2023). GPTQ: Accurate post-training quantization for generative pre-trained transformers. *ICLR*.
- Ilharco, G., et al. (2023). Editing models with task arithmetic. *ICLR*.
- Dettmers, T., Pagnoni, A., Holtzman, A., & Zettlemoyer, L. (2023). QLoRA: Efficient finetuning of quantized LLMs. *NeurIPS*.
- Yadav, P., et al. (2023). TIES-Merging: Resolving interference when merging models. *NeurIPS*.
- Delétang, G., et al. (2024). Language modeling is compression. *ICLR*.
- Lin, J., et al. (2024). AWQ: Activation-aware weight quantization for LLM compression and acceleration. *MLSys*.
- Tseng, A., et al. (2024). QuIP#: Even better LLM quantization with Hadamard incoherence and lattice codebooks. *ICML*.

## Competitive Programming Resources

| Resource | Focus |
|----------|-------|
| [CP-Algorithms](https://cp-algorithms.com) | Implementation guides with proofs |
| [AtCoder Library](https://atcoder.github.io/ac-library/) | Reference implementations in C++ |
| [USACO Guide](https://usaco.guide) | Structured curriculum by difficulty |
| [Codeforces](https://codeforces.com) | Problems, editorials, and blog posts |
| Stanford ICPC Notebook | Competition templates |

## Online Resources

- [Visualgo](https://visualgo.net). Step-through animations of most structures in this book
- [Open Data Structures](https://opendatastructures.org). Pat Morin's free textbook, with code in several languages
- [Big-O Cheat Sheet](https://www.bigocheatsheet.com). Quick complexity reference
- [GeeksforGeeks](https://www.geeksforgeeks.org). Implementation tutorials; verify against a primary source
- [Papers We Love](https://paperswelove.org). Curated CS papers with discussion
