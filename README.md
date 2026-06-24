# Gitit

Gitit is a lightweight **Git-inspired version control system built in Python** to explore and implement core Git concepts from scratch. It supports essential version control operations such as repository initialization, staging, committing, viewing commit history, branch creation, and branch checkout.

## Features

Gitit currently supports:

* **`init`** – initialize a new repository
* **`add`** – stage files into the index
* **`commit`** – create commits from staged changes
* **`log`** – display commit history
* **`checkout`** – switch between branches / create and switch to a new branch
* **`branch`** – list, create, and delete branches

## Functionalities Implemented

* Custom repository structure with internal metadata storage
* Blob, tree, and commit object handling
* SHA-1 based object hashing
* File compression and storage using `zlib`
* Staging area / index management
* Commit history tracking
* Branch creation, deletion, and switching
* Checkout support with working directory restoration across branches

## Tech Stack

* **Language:** Python
* **Libraries:** `argparse`, `pathlib`, `hashlib`, `zlib`, `json`

## Usage

### Initialize a repository

```bash id="pwxmb0"
py main.py init
```

### Add a file

```bash id="ebfomd"
py main.py add filename.txt
```

### Add all files in a folder

```bash id="1e3o9q"
py main.py add .
```

### Commit staged changes

```bash id="qotw9u"
py main.py commit -m "Initial commit"
```

### View commit history

```bash id="j0gq2r"
py main.py log
```

### Create and switch to a new branch

```bash id="jzafga"
py main.py checkout -b newbranch
```

### Switch to an existing branch

```bash id="n6j1ad"
py main.py checkout master
```

### List all branches

```bash id="5h8ad2"
py main.py branch
```

## Project Structure

Gitit creates its own internal repository metadata directory to store:

* object database
* branch references
* HEAD pointer
* index / staging information

