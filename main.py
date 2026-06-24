from __future__ import annotations
from typing import Dict,Tuple,List
import argparse
import sys
from pathlib import Path 
import json
import hashlib
import zlib
import time 
import traceback




class gitobj:
    def __init__(self,obj_type:str,content:bytes):
        self.type=obj_type
        self.content=content
    def hash(self)->str:
        #takes bytes content and creates a sha1 hash of it  
        # <type><size> \0 <content> 
        # header= <type><size>
        header=f"{self.type} {len(self.content)} \0".encode()
        return hashlib.sha1(header+self.content).hexdigest()
    def serialize(self)->bytes:
        #given content we return the compressed version of it 
        #  the compression must be completely lossles
        header=f"{self.type} {len(self.content)} \0".encode()
        return zlib.compress(header+self.content)
        #we used instance here that is self because logic depended on instance spe4cific states like type and content 


    @classmethod
    def deserialize(cls,  data:bytes)->gitobj:
        # here we dont need instance specific states, 
        # we just directly apply the funciton to an entire class not a specific variable 
        # when we want to create a new instance entirely we use CLASS METHOD 
        decompressed = zlib.decompress(data)
        null_idx = decompressed.find(b"\0")
        header = decompressed[:null_idx].decode()
        content = decompressed[null_idx + 1 :]

        parts = header.split()
        obj_type = parts[0]

        return cls(obj_type, content)

class blob(gitobj):
    # blob stores the acutal content of the file, doesnt store the filename  or the path, 
    # path and size is storedd in tree objects 
    # so for ex, if two files have the exact same content, only one hash and seralization is created for both of them, in obj/trees both the file names are mapped to this opne hash and serialization 
    def __init__(self, content:bytes):
        super().__init__("blob", content)

    def get_content(self)->bytes:
        return self.content

   
class Tree(gitobj):
    def __init__(self, entries:List[Tuple[str,str,str]]=None):
        self.entries=entries or []
        content=self.serialize_entries()
        super().__init__("tree", content)

    def serialize_entries(self)->bytes:
        #  <mode> <name>\0<hash>
        content=b""
        for mode,name,objhash in sorted(self.entries):
            # sorted to ensure consistency accross multiple highlights
            content+=f"{mode} {name}\0".encode()
            content+=bytes.fromhex(objhash)

        return content

    def add_entry(self, mode :str,name:str, objhash:str):
        self.entries.append([mode,name,objhash])
        self.content=self.serialize_entries()
    
    @classmethod
    # given content we are creating a tree
    def from_content(cls,content:bytes)->Tree:
        tree=cls()
        i=0
        while i<len(content):
            findnull=content.find(b"\0",i)
            if findnull == -1:
                break
            mn=content[i:findnull].decode()
            mode, name= mn.split(" ",1)
            objhash=content[findnull+1: findnull+21].hex()
            # we know that sha1 alwaysa has 21 size 
            tree.entries.append([mode,name,objhash])
            i=findnull+21
        return tree

            
class commit(gitobj):
    def __init__(self, tree_hash:str, parent_hash:str,author:str,committer:str, msg:str, timestamp:int=None):
        self.tree_hash=tree_hash
        self.parent_hash=parent_hash
        self.author=author
        self.committer=committer
        self.msg=msg
        self.time=timestamp or int(time.time())    
        content=self.serialize_commit()
        super().__init__("commit", content)
    def serialize_commit(self):
        lines=[f"tree {self.tree_hash}"]
        for par in self.parent_hash:
            lines.append(f"parent {par}")
        lines.append(f"author {self.author} {self.time} +0000")
        lines.append(f"committer {self.committer} {self.time} +0000")
        lines.append("")
        lines.append(self.msg)
        # lines as list used instead of string to optimize time complexity 
        return "\n".join(lines).encode() 

    @classmethod
    def from_content(cls,content:bytes)->commit:
        lines=content.decode().split("\n")
        tree_hash=None
        parent_hashes=[]
        author=None
        committer=None
        message=""
        i=0
        for i, line in enumerate(lines):
            if line.startswith("tree "):
                tree_hash = line[5:]
            elif line.startswith("parent "):
                parent_hashes.append(line[7:])
            elif line.startswith("author "):
                author_parts = line[7:].rsplit(" ", 2)
                author = author_parts[0]
                timestamp = int(author_parts[1])
            elif line.startswith("committer "):
                committer_parts = line[10:].rsplit(" ", 2)
                committer = committer_parts[0]
            elif line == "":
                message_start = i + 1
                break

        message = "\n".join(lines[message_start:])
        commit = cls(tree_hash, parent_hashes, author, committer, message, timestamp)
        return commit 

         

class repo:
    def __init__(self,path="."):#constructore - runs automatically when you creqate a class 
        self.path=Path(path).resolve()  # self is the current object being created 
        self.gitit=self.path/".gitit" # creates .gitit where everything is stored 

        # objects folder
        self.obj=self.gitit/"obj" 
        
        #ref dir 
        self.refs=self.gitit/"refs"
        self.head_dir=self.refs/"heads" # this will have all the branch names

        #head file 
        self.head=self.gitit/"head"

        #index
        self.index=self.gitit/"index"
    def init(self)->bool:
        if self.gitit.exists():
            return False
        #creates and initialises a new git repo when init 
        self.gitit.mkdir()
        self.obj.mkdir()
        self.refs.mkdir()
        self.head_dir.mkdir()
        
        
        # creating a head , pointing it to a master branch 
        self.head.write_text("refs: refs/heads/master\n")

        #index stores the file in json , has mapping bn file name and hash related to it 
        self.index.write_text(json.dumps({}, indent=2))

        print(f"initialised empty git repo in {self.gitit}")
        return True

    def add_path(self, path: str) -> None:
        full_path=self.path /path
        if not full_path.exists():
            raise FileNotFoundError(F"path {full_path} does not exists")
        elif full_path.is_file():
            self.add_file(path)
        elif full_path.is_dir():
            self.add_dir(path)
        else:
            raise ValueError(f"{full_path} is neither file nor dir ")
        
    def add_dir(self,path : str):
        # recursively traverse the dir 
        # create blob for all files 
        full_path=self.path /path
        if not full_path.exists():
            raise FileNotFoundError(F"dir {full_path} does not exists")
        if not full_path.is_dir():
            raise ValueError(f"{full_path} is not a dir ")
        # .rglob retutrns everything from the given path all files and dir inside it 
        index=self.load_index()
        add_count=0
        protected = {".gitit", ".git", "main.py", "__pycache__"}

        for fp in full_path.rglob("*"):#to get everything from the foldeer
            if fp.is_file():
                if any(part in protected for part in fp.parts):
                    continue
                rel_path = str(fp.relative_to(self.path))
                self.add_file(rel_path)
                add_count += 1

        # self.save_index(index)
        if add_count>0:
            print(f"added {add_count} files from {full_path}")
        else:
            print(f"dir {full_path} is already upto date")


    def store_obj(self,obj:gitobj)->str:
            # EXAMPLE 
            # if a file has =aaf4c61ddcc5e8a2dabede0f3b482cd9aea9434d
            #   then gitit will create a dir inside obh called aa
            # so it becomes /.gitit/obj/aa
            # then inside this we will store the actual file 
            # then inside /aa we store the rest of hash as a string filename, without any extennsion 
            # .gitit/obj/aa/f4c61ddcc5e8a2dabede0f3b482cd9aea9434d

            obj_hash=obj.hash()
            obj_dir=self.obj/obj_hash[:2]
            obj_file=obj_dir/obj_hash[2:]

            if not obj_file.exists():
                obj_dir.mkdir(exist_ok=True)
                obj_file.write_bytes(obj.serialize())
            
            return obj_hash
    
    def load_index(self)->Dict[str,str]:
        if not self.index.exists():
            return {}
        try: 
            return json.loads(self.index.read_text())
        except:
            return {}
    def save_index(self,index: Dict[str,str]):
        self.index.write_text(json.dumps(index, indent=2)) 

    # type of object
    #  BLOB, commit, trees, tags 
    def add_file(self,path:str) -> None:
        full_path=self.path /path
        if not full_path.exists():
            raise FileNotFoundError(F"path {full_path} does not exists")
        # read file content 
        content=full_path.read_bytes()
        # create BLOB object from the content -- binary large objects 
        b=blob(content)
        # store blob obj in db .git/obj 
        bhash=self.store_obj(b)

        #  update index to include this file
        #  index mapping bn file path and the hash 
        ind=self.load_index()
        ind[path]=bhash
        self.save_index(ind)

        print(f"added {path} to index with hash {bhash}")
    
    def create_tree_from_index(self)->str:
        index = self.load_index()
        if not index:
            tree=Tree()
            return self.store_obj(tree)
        # tree_hash=self.create_tree()
        dirs={}
        files={}
        for fp,bhash in index.items():
            parts=fp.split("/")

            if len(parts)==1:
                # file in root folder 
                files[parts[0]]=bhash
            else:
                # file is in some sub dir 
                dir_name=parts[0]
                if dir_name not in dirs:
                    dirs[dir_name]={}
                current=dirs[dir_name]
                for p in parts[1:-1]:
                    if p not in current:
                        current[p]={}
                    current=current[p]
                current[parts[-1]]=bhash
        def create_tree(entries_dict:Dict):
            tree=Tree()
            for name, bhash in entries_dict.items():
                # bhash here can be the actual bhash, or val for a dict     
                if isinstance(bhash,str):
                    # if it is just a file directly, it will just have a blob hash
                    tree.add_entry("100644",name, bhash)
                if isinstance(bhash, dict):
                    # if it is a nested folder 
                    subtree_hash=create_tree(bhash)
                    tree.add_entry("40000",name,subtree_hash)
            return self.store_obj(tree)
        root_entr={**files}
        for dirname, dir_cont in dirs.items():
            root_entr[dirname]=dir_cont
        return create_tree(root_entr)

    def get_curr_branch(self)->str:
        if not self.head.exists():
            return "master"
        h=self.head.read_text().strip()
        if h.startswith("refs: refs/heads/"):
            return h[17:]
        return "head"

    def get_branch_commit(self,curr_branch:str):
        branch=self.head_dir/curr_branch
        if branch.exists():
            return branch.read_text().strip()
        return None
    
    def set_branch_commit(self,curr_branch:str,comm_hash:str):
        branch=self.head_dir/curr_branch
        branch.write_text(comm_hash+"\n")


    def load_obj(self, obj_hash:str)->gitobj:
        obj_dir=self.obj/ obj_hash[:2]
        obj_file=obj_dir/obj_hash[2:]
        if not obj_file.exists():
            raise FileNotFoundError(f"object {obj_hash} does not exist")
        return gitobj.deserialize(obj_file.read_bytes()) 


    def commit(self, message:str, author:str="gitit user <user@gitit.com>",):
        # create a tree obj from index 
        tree_hash=self.create_tree_from_index()
        curr_branch=self.get_curr_branch()
        # refs/href has all the breanches, with their commit hashes 
        parent_comm=self.get_branch_commit(curr_branch)
        par_hash=parent_comm or []


        # every time we commit we clear the index, 
        # so if a file is already committed , and no changes have been made after the last commit , how do we check it 
        # since we clear the index file everytime we commit, we will check if index is null
        # so basically this logic handles the case, where the staging area is empty and the user tries to commit 
        index=self.load_index()
        if not index:
            print("nothing to commit, working tree clean")
            return None

        if parent_comm:
            par_git_obj=self.load_obj(parent_comm)
            par_commit_data=commit.from_content(par_git_obj.content)
            # now we get the tree hash 
            if tree_hash==par_commit_data.tree_hash:
                print("nothing to commit, working tree clean")
                return None




        comm=commit(tree_hash,par_hash,author,author,message)
        comm_hash=self.store_obj(comm)

        self.set_branch_commit(curr_branch,comm_hash)
        self.save_index({})
        print(f"created commit {comm_hash} on {curr_branch} ")
        return comm_hash
    
    def get_files_from_tree(self,tree_hash:str,prefix:str=""):
        # to recursively get all the file paths from the commits tree,
        # used to get the file set, which contains all the files to be cleared when switching branches

        files=set()
        try:
            tree_obj=self.load_obj(tree_hash)
            tree_tree=Tree.from_content(tree_obj.content)
            for mode,name, obj_hash in tree_tree.entries:
                full_name=f"{prefix}{name}"
                if mode.startswith("100"):
                    files.add(full_name)
                elif mode.startswith("400"):
                    subtree_files=self.get_files_from_tree(obj_hash,f"{full_name}/")
                    files.update(subtree_files)
        except Exception as e:
            print(f"warning, couldnt    read from tree {tree_hash}: {e}")
        return files

    def restore_tree(self, tree_hash:str,path:str):
        # reconstructs files/dir/blob objects stored in tree hash of a commit 
    
        tree_obj=self.load_obj(tree_hash)
        tree_tree=Tree.from_content(tree_obj.content)
        for mode,name, obj_hash in tree_tree.entries:
            full_path=path/name
            if mode.startswith("100"):
                blob_obj=self.load_obj(obj_hash )
                b=blob(blob_obj.content)
                full_path.write_bytes(b.content)
            elif mode.startswith("400"):
                full_path.mkdir(exist_ok=True)
                self.restore_tree(obj_hash,full_path)
                



    def clear_working_dir(self,branch:str,ftc:set[str]):
        # deletes all the files in the current branch, restores all teh files from target branch 
        # target branch = branch we are switching to 
        # so this fn gets all the files from current branch , deletes them from the dir using the unlink function
        # changes head to point to the new branch 


        
        # get commit of the newest branch we are on 
        target_comm_hash=self.get_branch_commit(branch)
        if not target_comm_hash:
            return
        # traverse over all the ftc and remove them 
        protected = {".gitit", ".git", "main.py", "__pycache__"}
        for rel_path in sorted(ftc):
            rel = Path(rel_path)
            # we will first create the absolute path from rel_path
            if rel.parts and rel.parts[0] in protected:
                continue
            full_path=self.path/rel_path
            try:
                if full_path.is_file():
                    full_path.unlink()# removing the ftc file paths from the directory 
            except Exception:
                pass

        target_comm_obj=self.load_obj(target_comm_hash)
        target_commit=commit.from_content(target_comm_obj.content)
        # print("PARSED TREE HASH:", target_commit.tree_hash)
        # print(target_comm_obj.content.decode())
        if target_commit.tree_hash:
            self.restore_tree(target_commit.tree_hash,self.path)
        self.save_index({})
        


    def checkout(self,branch:str,create_branch:bool):
        # work flow of checkout
        # collect files on the curr branch ie the curr branches latest commit 
        # all tracked files from the previous branch's latest commit-- recursively decoding the tree hash of the prev commit 
        # check if target branch exists, or create branch accordingly 
        # move head to point to it 
        # clear_working_dir to clear files from prev branches latest commit 
        # restore_tree reconstructs files from target branches latest commit -- to reconstruct the target branch as it was the last before we switched brancehs 

        # *** when CREATING A NEW BRANCH -- the latest commit on the current branch is carried forward to the new created branch *****
        
        prev_branch=self.get_curr_branch()
        files_to_clear=set()
        try:
            prev_comm_hash=self.get_branch_commit(prev_branch)
            if prev_comm_hash:
                prev_comm_obj=self.load_obj(prev_comm_hash)
                prev_comm=commit.from_content(prev_comm_obj.content)
                if prev_comm.tree_hash:
                    files_to_clear=self.get_files_from_tree(prev_comm.tree_hash)
        except Exception:
            files_to_clear=set()
        
        branch_file=self.head_dir/branch
        if not branch_file.exists():
            if create_branch:
                if prev_comm_hash:
                    self.set_branch_commit(branch,prev_comm_hash)
                    print(f"created new branch {branch}")
                else:
                    print("no commits yet, cant create new branch")
                    return
            else:
                print(f"{branch} not found"
                    )
                return
        self.head.write_text(f"refs: refs/heads/{branch}")
        
        
        # restore working dir, remove file_to_clear, add committed files 
        self.clear_working_dir(branch,files_to_clear)
        
        print(f"switched to branch {branch}")
    

    def branch(self,name:str,delete:bool=False):
        if delete and name:
            branch_file=self.head_dir/name
            if branch_file.exists():
                branch_file.unlink()
                print(f"branch {name} deleted successfully")
                return
            else:
                print(f"branch {name} not found")
                return
        if name:
            # to create a new branch 
            curr_branch=self.get_curr_branch()
            curr_comm=self.get_branch_commit(curr_branch)
            if curr_comm:
                self.set_branch_commit(name, curr_comm)
                print(f"new branch {name} created")
            else:
                print("no commits,cant create new branch")

        else:
            curr_branch=self.get_curr_branch()
            branches=[]
            for b in self.head_dir.iterdir():
                if b.is_file():
                    b=b.name
                    branches.append(b)
            
            for b in branches:
                
                curr="* " if b==curr_branch else "  "
                print(f"{curr}{b}")

    def log(self,max:int=10):
        curr_branch=self.get_curr_branch()
        curr_comm=self.get_branch_commit(curr_branch)
        if not curr_comm:
            print(f"no commits on current branch{curr_branch}")
            return 
        c=0
        while curr_comm and c<max:
            comm_obj=self.load_obj(curr_comm)
            comm=commit.from_content(comm_obj.content)
            print(f"commit {curr_comm}")
            print(f"author: {comm.author}")
            print(f"date: {time.ctime(comm.time)}")
            print(f"\n      {comm.msg}")
            c+=1
            curr_comm=comm.parent_hash[0] if comm.parent_hash else None




        








            

def main():
    parser=argparse.ArgumentParser(
        description="simple git clone"
    )# to read the cli commands
    subparsers=parser.add_subparsers(
        dest="cmd", # cmd var will have the command on cli 
        help="available cmds"
    )

    #init
    init_parse=subparsers.add_parser("init",help="to initialize a new repo")
    #add
    add_parse=subparsers.add_parser("add",help="to add new files")
    add_parse.add_argument(
        "paths", nargs="+", help="adding one or more files"
    )
    
    
    # commit 
    commit_parse=subparsers.add_parser("commit",help="to create a new commit")
    # git commit -m "message"
    commit_parse.add_argument("-m","--message", help="commit message", required=True)
    commit_parse.add_argument("-author", help="author name and email", required=False)
    

    # checkout 
    checkout_parser=subparsers.add_parser("checkout",help="create/move to a new branch")
    checkout_parser.add_argument("branch", help="branch to switch to")
    checkout_parser.add_argument("-b","--create-branch",action="store_true",help="create and switch to a new branch")

    # branch 
    branch_parser=subparsers.add_parser("branch", help="list all existing branches")
    branch_parser.add_argument("name",nargs='?')
    branch_parser.add_argument("-b","--create-branch",action="store_true",help="create and switch to a new branch")
    branch_parser.add_argument("-d","--delete",action="store_true",help="to delete the branch")

    # log 
    log_parser=subparsers.add_parser("log",help="to list out all the commits on the current branch")
    log_parser.add_argument("-n","--max_count", type=int, default=10,help="limit commits shown")

    args=parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return 
    r=repo()
    try:
        if args.cmd=="init":
            
            if not r.init():
                print("repo already exists")
                return
        elif args.cmd=="add":
            if not r.gitit.exists():
                print("repo doesnt a exist")
                return 
            for path in args.paths:
                r.add_path(path)
        elif args.cmd=="commit":
            if not r.gitit.exists():
                print("repo doesnt a exist")
                return 
            author=args.author or "gitit user <user@gitit.com>"
            r.commit(args.message,author)
        elif args.cmd=="checkout":
            if not r.gitit.exists():
                print("repo doesnt a exist")
                return 
            r.checkout(args.branch, args.create_branch)
        elif args.cmd=="branch":
            if not r.gitit.exists():
                print("repo doesnt a exist")
                return 
            r.branch(args.name, args.delete)
        elif args.cmd=="log":
            if not r.gitit.exists():
                print("repo doesnt a exist")
                return 
            r.log(args.max_count)
        
        
    

    except Exception as e:
        traceback.print_exc()
        sys.exit(1)

    # print(args)

main()
