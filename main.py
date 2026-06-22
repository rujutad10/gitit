from __future__ import annotations
from typing import Dict,Tuple,List
import argparse
import sys
from pathlib import Path 
import json
import hashlib
import zlib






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
        decompress=zlib.decompress(data)
        find_null=decompress.find(b"\0")
        header=decompress[:find_null]
        content=decompress[find_null+1:]
        
        obj_type,size=header.split(" ")
        return cls(obj_type,content)

class blob(gitobj):
    # blob stores the acutal content of the file, doesnt store the filename  or the path, 
    # path and size is storedd in tree objects 
    # so for ex, if two files have the exact same content, only one hash and seralization is created for both of them, in obj/trees both the file names are mapped to this opne hash and serialization 
    def __init__(self, content:bytes):
        super().__init__("blob", content)

    def get_content(self)->bytes:
        return self.content

   
class Tree(gitobj):
    def __init__(self, entries:List[Tuple[str,str,str]]):
        self.entries=entries or []
        content=self.serialize_entries()
        super().__init__("tree", content)

    def serialize_entries(self)->bytes:
        #  <mode> <name>\0<hash>
        content=b""
        for mode,name,objhash in sorted(self.entries):
            # sorted to ensure consistency accross multiple highlights
            content+=f"{mode} {name}\0{objhash}".encode()
            content+=bytes.fromhex(objhash)

        return content

    def add_entry(self, mode :str,name:str, objhash:str):
        self.entries.append(mode,name,objhash)
        self.content=self.serialize_entries()
    
    @classmethod
    # given content we are creating a tree
    def from_content(cls,content:bytes)->Tree:
        tree=cls()
        i=0
        while i<len(content):
            findnull=content.find(b"\0",i)
            if findnull is -1:
                break
            mn=content[i:findnull].decode()
            mode, name= mn.split(" ",1)
            objhash=content[findnull: findnull+21].hex()
            # we know that sha1 alwaysa has 21 size 
            tree.entries.append([mode,name,objhash])
            i=findnull+21
        return tree

            
        
         

class repo:
    def __init__(self,path="."):#constructore - runs automatically when you creqate a class 
        self.path=Path(path).resolve()  # self is the current object being created 
        self.gitit=self.path/".gitit" # creates .gitit where everything is stored 

        # objects folder
        self.obj=self.gitit/"obj" 
        
        #ref dir 
        self.refs=self.gitit/"refs"
        self.heads=self.refs/"heads" # this will have all the branch names

        #head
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
        self.heads.mkdir()
        
        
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
        for fp in full_path.rglob("*"):#to get everything from the foldeer
            if fp.is_file():
                if ".gitit" in fp.parts:
                    continue
                rel_path = str(fp.relative_to(self.path))
                self.add_file(rel_path)
                add_count += 1

        self.save_index(index)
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
    
    def create_tree(self)->str:
        index = self.load_index()
        if not index:
            tree=Tree()
            return self.store_obj(tree)
        keys=index.keys()
        tree_hash={}
        for k in keys:
            val=index[k]
            t_hash=val[:2]



    def commit(self, message:str, author:str="gitit user <user@gitit.com>",):
        # create a tree obj from index 
        tree_hash=self.create_tree()
        dirs={}
        files={}
        for fp,bhash in self.index.items():
            parts=fp.split("/")

            if len(parts)==1:
                # file in root folder 
                files[parts[0]]=bhash
            else:
                # file is in some sub dir 
                dir_name=parts[0]
                if dir_name not in dirs:
                    dir[dir_name]={}
                current=dirs[dir_name]
                for p in parts[1:-1]:
                    if p not in current:
                        current[p]={}
                    current=current[p]
                current[parts[-1]]=bhash
        root_entr={**files}
        for dirname, dir_cont in dirs.items():
            root_entr[dirname]=dir_cont
        
                
        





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
    args=parser.parse_args()
    
    # commit 
    commit_parse=subparsers.add_parser("commit",help="to create a new commit")
    # git commit -m "message"
    commit_parse.add_argument("-m","--message", help="commit message", required=True)
    commit_parse.add_argument("-author", help="author name and email", required=True)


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
            for p in args.paths:
                r.add_path(p)
        elif args.cmd=="commit":
            if not r.gitit.exists():
                print("repo doesnt a exist")
                return 
            author=args.author or "gitit user <user@gitit.com>"
            r.commit(p)

    

    except Exception as e:
        print(f"error:{e}")
        sys.exit(1)

    # print(args)

main()
