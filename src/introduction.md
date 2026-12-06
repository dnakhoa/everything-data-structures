# Preface

*Everything Data Structures*, by **Ngoc Anh Khoa Doan**, with the editorial help of Claude.

This book sets out to document every significant data structure in computer science, from the most elementary building blocks to the specialized structures used in research and in production systems. The study of data structures is not an academic exercise. It is the foundation that all efficient software is built on, and that now includes the software built around large language models.

The history of data structures mirrors the evolution of computing itself. When the stored-program design was set out in the 1940s (von Neumann's 1945 EDVAC report), programmers worked directly with raw memory addresses. As programs grew more complex, the need for organization became apparent, and the fundamental structures arrived quickly: linked lists with Newell, Shaw and Simon's IPL in 1955-56, arrays as a language feature with Fortran in 1957, and binary search trees around 1960. The 1960s and 1970s then supplied the theoretical frameworks to analyze them. The work of Donald Knuth in "The Art of Computer Programming" codified these structures and established the mathematical rigor that remains the standard today.

The subsequent decades brought new challenges: massive databases requiring disk-optimized structures, distributed systems demanding new approaches to consistency, and probabilistic methods that traded absolute correctness for space efficiency. The 2020s added another: embeddings created a new query type, nearest neighbor in hundreds of dimensions, and language models created new bottlenecks in GPU memory. The answers turned out to be graphs, quantization codebooks, page tables and radix trees. Each chapter of this book tells the story of how data structures evolved to meet these challenges.

This book is organized into six volumes. Volume I establishes the mathematical foundations and covers the fundamental structures every programmer must master. Volume II explores graphs, hash tables, and string structures. Volume III examines modern developments including probabilistic, spatial, persistent, and concurrent structures. Volume IV covers competitive-programming and research-grade structures. Volume V shows how network topologies and system designs are themselves data structures composed at scale. Volume VI applies that lens to AI systems: vector databases, retrieval-augmented generation, knowledge graphs, agent memory and LLM inference servers.

Whether you are a student encountering data structures for the first time, a practitioner seeking to optimize a production system, or a researcher exploring the frontiers of the field, this book aims to be your definitive reference.

**Ngoc Anh Khoa Doan**
