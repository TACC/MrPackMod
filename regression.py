##
## Regression tests
##

import argparse
import shlex
import os
import re
import pdb
import shutil
import sys
from typing import Any,Optional,TypedDict

from MrPackMod.basics  import clean_title,\
    echo_string,trace_string,echo_warning,trace_var,error_abort,\
    isnull,nonnull, nonzero_keyword,\
    line_strip_conditionals,create_dir,ModuleLoadStrategy
from MrPackMod.names   import package_names,scriptsdir_local,scriptsdir_name,builddir_name,\
    dir_variable,DirNamesDict
from MrPackMod.process import process_execute, process_initiate, \
    get_value_from_loaded,package_version_available
from MrPackMod.scripts import export_compilers_script,\
    file_to_exist_script,ldd_script,run_script,modules_load_script
from MrPackMod.install_cmake import cmake_configure_script,cmake_build_script
from MrPackMod.install_make  import make_build_script
from MrPackMod.testing import start_test_stage,end_test_stage,success_failure_in_logfile,\
    OutputDict

#
# Parse the cmake/existence options lien into a dict
#
def parse_command( testtype : str, test_options: str, **kwargs: Any ) -> dict[str, Any]:
    parser = argparse.ArgumentParser\
        ( prog=f"mpm_{testtype}_tester",
          description="CMake based tester for MrPackMod regression tests",
          add_help=True )
    # running
    parser.add_argument( '-r',"--run",        action='store_true', default=False )
    parser.add_argument( '--run_in_dir' )
    parser.add_argument( '--run_args',        default="" ) # should be no default
    parser.add_argument( '-v',"--value" )
    parser.add_argument( '--cmake_options' )

    parser.add_argument( '-k','--keywords'  , default="" )
    parser.add_argument( '-p',"--run_prefix", default="./" )
    # existence
    parser.add_argument( '-l',"--ldd",        action='store_true', default=False )
    parser.add_argument( '-x',"--executable", action='store_true', default=False )
    parser.add_argument( "-d","--dir" )

    # grep in file
    parser.add_argument( "-g","--grep" )

    # universal
    parser.add_argument( '--title',default="some cmake test" )
    parser.add_argument( '--note' )
    parser.add_argument( 'program', nargs=1, help=f"program.c" )

    argument_list = shlex.split( f"{test_options}" )
    arguments  = parser.parse_args( argument_list )
    # convert argparse namespace to dictionary
    arguments_dict : dict = vars(arguments)
    arguments_dict["do_run"]  = arguments.run or arguments.run_in_dir
    arguments_dict["dirtype"] = arguments.dir
    arguments_dict["program"] = arguments.program[0]

    trace_string( f" .. parameters: {arguments_dict}",**kwargs )
    return arguments_dict

##
## Add lines to a process for testing the existence of a file
## In case we grep something in that file, return the name of the grep file
##
def execute_grep(
        package: str, dirtype: str, program: str, grep: str, **kwargs: Any, ) -> str:
    _,file_to_test,file_to_report = file_to_exist_names( package,dirtype,program,**kwargs )
    # with directories in place, does the actual file exist?
    program_clean = re.sub( '/','',program )
    grep_output_file : str = f"{os.getcwd()}/{program_clean}_grep.out"
    process_execute\
        ( f"""
if [ -f \"{file_to_test}\" ] ; then
    grep \"{grep}\" {file_to_test} >{grep_output_file} 2>&1 ; 
fi
""",
          **kwargs, )
    return grep_output_file

def can_load_module( title : str, modver : str,**kwargs : dict[str,Any] ) \
        -> tuple[list[str],list[str]]:
    #return [ "SUCCESS we are not testing this yet" ],[]
    output : OutputDict = \
        start_test_stage( title, **{ **kwargs, "package":modver }, )
    dirnames : DirNamesDict = {
        "scriptsdir":output.get( "logdir",scriptsdir_local(**kwargs) ),
        "srcdir":kwargs.get("startdir","."),
        "builddir":create_dir( "build",**kwargs ),
        "prefixdir":".",
    }
    # Execute script and get success msg or None
    res : Optional[str] = get_value_from_loaded(
        modules_load_script,[modver],**{ **kwargs,**output,**dirnames } )
    success,failure = end_test_stage( [],[],output,**kwargs )
    print( f"load {modver}: {failure}" )
    return success,failure

## VLE
## this one doesn't seem to be used....
def do_ldd_test(
        title : str,
        fileargs : list[str,str,str],
        # package : str, dirtype : str, program : str,
        success : list[str],failure : list[str],**kwargs : Any,
        ) -> tuple[list[str],list[str]]:

    package,dirtype,program = fileargs
    program_clean : str = re.sub( '/','',program )
    output : OutputDict = \
        start_test_stage( f"{title}, ldd test", **{ **kwargs, "package":program_clean }, )
    dirnames : DirNamesDict = {
        "scriptsdir":output["logdir"],
        "srcdir":kwargs.get("startdir",".")+"/"+dirtype,
        "builddir":create_dir( "build",**kwargs ),
        "prefixdir":os.getenv( dir_variable(package,dirtype) )
    }
    res : Optional[str] = get_value_from_loaded(
        ldd_script,[program,dirnames],**{ **kwargs,**output } )
    success,failure = end_test_stage( success,failure,output,**kwargs )
    return success,failure

class RundataDict(TypedDict):
    programname : str
    testdir    : Optional[str]
    runprefix  : Optional[str]
    rundir     : Optional[str]
    builddir   : Optional[str]
    runargs    : Optional[str]

def do_existence_test(
        test_definition: str, **kwargs: Any,
        ) -> tuple[list[str], list[str]]:

    run_config : dict = test_definition_to_dict( "existence",test_definition,**kwargs )
    trace_string( f" .. as dict: {run_config}",**kwargs )
    testtitle       : str = run_config["testtitle"]
    testdir         : str = run_config["dir"]
    program         : str = run_config["program"]
    scriptsdirlocal : str = scriptsdir_local(**kwargs)
    scriptsdir      : str = kwargs.get("startdir")+f"/{scriptsdirlocal}_"+program
    success  : list[str] = []; failure  : list[str] = []

    run_config["chdir"]   = create_dir( "build",**kwargs ) ## ??

    #
    # existence
    #
    package,dirtype,program,grep,executable = \
        run_config["package"],run_config["dirtype"],run_config["program"],\
        run_config["grep"],run_config["executable"]
    fileargs : list[str] = [ package,dirtype,program,"",executable ] # grep,executable
    output : OutputDict = \
        start_test_stage( f"{testtitle}, existence test",**{ **kwargs,**run_config } )
    retval : Optional[str] = get_value_from_loaded(
        file_to_exist_script,fileargs,
        **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # ldd
    #
    if run_config.get("ldd"):
        tester_dirnames : DirNamesDict = get_tester_dirnames\
            (program,**{ **kwargs, 'noparse':run_config.get("dir")=="bin"} )
        tester_dirnames["testdir"] = os.getenv( dir_variable(package,dirtype) )
        tester_dirnames["prefixdir"] = tester_dirnames["builddir"]
        output = start_test_stage( "ldd",**{ **kwargs,"package":program } )
        res = get_value_from_loaded(
            ldd_script,[ program,tester_dirnames ],
            **{ **kwargs,**output,'scriptsdir':scriptsdir } )
        success,failure = end_test_stage( success,failure,output,**kwargs )
        # success,failure = do_ldd_test\
        #     ( f"ldd on {program}",fileargs[:3],success,failure,
        #       **{ **kwargs,**run_config } )

    if False:
        scriptsdirlocal = scriptsdir_local(**configuration)
        dirnames : DirNamesDict = {
            "scriptsdir":kwargs.get( "scriptsdir",kwargs.get("startdir",".")+f"/{scriptsdirlocal}" ),
            "srcdir":filedir,
            "builddir":filedir, ## ldd script uses builddir as location 
            "prefixdir":"" # for testing it's enough to have the result in `build',
        }
        output = \
            start_test_stage( f"{testtitle}, ldd test", **{ **kwargs, **run_config } )
        retval = get_value_from_loaded(
            ldd_script,
            [ program,dirnames ],
            **{ **kwargs,**output,'scriptsdir':scriptsdir  } )
        success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # run!
    #
    if run_config.get("do_run"):
        dirnames : DirNamesDict = {
            "scriptsdir" : "",
            "scrdir"     : None,
            "builddir"   : run_config.get("run_in_dir"),
            "prefixdir"  : run_config.get("run_prefix","./"),
        }
        success,failure = do_run_test(
            testtitle,
            program,dirnames,run_config.get("run_args"),run_config.get("run_value"),
            success,failure,**{ **kwargs,'scriptsdir':scriptsdir} )
    return success,failure

def do_run_test( title : str,
                 programname : str,dirnames : DirNamesDict,
                 runargs : str,testvalue : str,
                 success : list[str],failure : list[str],**kwargs : Any
                ) -> tuple[list[str],list[str]]:
    output = start_test_stage( f"{title}, run", **{ **kwargs,"package":programname } )
    res : Optional[str] = get_value_from_loaded(
        run_script,[ programname,dirnames,runargs,testvalue ],**{ **kwargs,**output } )
    success,failure = end_test_stage( success,failure,output,**kwargs )
    if ( res is not None ) and ( returnval := re.search( r"SUCCESS.*\[([^\[\]]+)\]",res ) ):
        outputval = returnval.groups()[0]
        if testvalue := kwargs.get("testvalue"):
            print( f"Comparing output={outputval} against {testvalue}" )
    return success,failure

def do_cmake_test( test_definition: str, **kwargs: Any, ) -> tuple[list[str], list[str]]:

    # convert definition option to dict
    run_config : dict = test_definition_to_dict( "cmake",test_definition,**kwargs )

    # get test parameters
    scriptsdirlocal : str = scriptsdir_local(**kwargs)
    testtitle  : str           = run_config["testtitle"]
    cmakeopts  : Optional[str] = run_config.get("cmake_options")
    program    : str           = run_config["program"]
    scriptsdir : str           = kwargs.get("startdir")+f"/{scriptsdirlocal}_"+program

    # settings for building, later overwritten for running
    dirnames = get_tester_dirnames(program,**kwargs)

    success : list[str] = []; failure : list[str] = []

    #
    # Cmake & compile
    #
    output : OutputDict = \
        start_test_stage(
            "cmake build and make",**{ **kwargs,"package":program } )
    res : Optional[str] = get_value_from_loaded(
        cmake_configure_script,
        [ program,{ **dirnames,'cmakeopts':cmakeopts} ],
        **{ **kwargs, **output, 'pkgconfig':"yes", 'cmakeconfig':"yes",'scriptsdir':scriptsdir } )
    failed : bool = ( res is not None ) and ( re.match( 'FAILURE',res ) is not None )
    if not failed:
        res = get_value_from_loaded(
            cmake_build_script,[ program,dirnames ],
            **{ **kwargs,**output,'scriptsdir':scriptsdir } )
        failed = ( res is not None ) and ( re.match( 'FAILURE',res ) is not None )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # Check library dependencies satisfied & run
    #
    output = start_test_stage( "ldd",**{ **kwargs,"package":program } )
    res = get_value_from_loaded(
        ldd_script,[ program,dirnames ],
        **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # Run
    #
    if run_config.get("do_run"):
        success,failure = do_run_test(
            testtitle,
            program,dirnames,
            run_config.get("run_args"),
            run_config.get("test_value"),            
            success,failure,
            **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    return success,failure

    # if ( name_ext := re.search( r'^(.+)\.(.+)$',program ) ) is not None:
    #     programname,programext = name_ext.groups()
    #     run_config["programname"] = programname
    #     run_config["programext"]  = programext
    # else: error_abort( f"Can not parse <<{program}>> as name.ext",**kwargs )

##
## test for cmake output;
## this does the configuration part of a cmake test
##
def do_cmakevar_test( test_definition: str, **kwargs: Any, ) -> tuple[list[str], list[str]]:

    # convert definition option to dict
    run_config : dict = test_definition_to_dict( "cmake",test_definition,**kwargs )

    # get test parameters
    testtitle  : str           = run_config["testtitle"]
    cmakeopts  : Optional[str] = run_config.get("cmake_options")
    program    : str           = run_config["program"]
    grep       : str           = run_config.get("grep")
    scriptsdir : str           = kwargs.get("startdir")+"/mpmscripts_"+program

    # settings for building, later overwritten for running
    dirnames = get_tester_dirnames(program,**kwargs)

    success : list[str] = []; failure : list[str] = []

    #
    # Cmake & compile
    #
    output : OutputDict = \
        start_test_stage(
            "cmake build and make",**{ **kwargs,"package":program } )
    res : Optional[str] = get_value_from_loaded(
        cmake_configure_script,
        [ program,{ **dirnames,'cmakeopts':cmakeopts,'grep':grep } ],
        **{ **kwargs, **output, 'pkgconfig':"yes", 'cmakeconfig':"yes",'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    return success,failure

def do_make_test(
        test_definition: str,**kwargs: Any, ) -> tuple[list[str], list[str]]:

    run_config : dict = test_definition_to_dict( "make",test_definition,**kwargs )
    testtitle : str = run_config["testtitle"]
    program : str = run_config["program"]
    scriptsdir : str = kwargs.get("startdir")+"/mpmscripts_"+program
    tester_dirnames = get_tester_dirnames(program,**kwargs)
    success : list[str] = []; failure : list[str] = []

    # if ( name_ext := re.search( r'^(.+)\.(.+)$',program ) ) is not None:
    #     programname,programext = name_ext.groups()
    #     run_config["programname"] = programname
    #     run_config["programext"]  = programext
    # else: error_abort( f"Can not parse <<{program}>> as name.ext",**kwargs )

    # programsrcdir    : str = os.getcwd()+"/"+programext
    # programbuilddir  : str = create_dir( "build",**kwargs )
    # prefixdir        : str = "" # for testing it's enough to have the result in `build'
    # prog_and_dirs : list[str] = [programname,programsrcdir,programbuilddir,prefixdir]

    #
    # Make compilation
    #
    output : OutputDict = \
        start_test_stage( "make compile",**{ **kwargs,"package":program, } )
    res : Optional[str] = get_value_from_loaded(
        make_build_script,[program,tester_dirnames],
        **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )
    return success,failure

    #
    # execution
    #
    output = start_test_stage( "exec",**{ **kwargs,"package":name,"installing":False, } )
    # are library dependencies satisfied
    process_execute( f"ldd {name}",**kwargs,**output )
    # run!
    if do_run:
        process_execute( f"./{name}",**kwargs,**output )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    return success,failure

def do_make_test(
        test_definition: str,**kwargs: Any, ) -> tuple[list[str], list[str]]:

    run_config : dict = test_definition_to_dict( "make",test_definition,**kwargs )
    testtitle : str = run_config["testtitle"]
    program : str = run_config["program"]
    scriptsdir : str = kwargs.get("startdir")+"/mpmscripts_"+program
    tester_dirnames = get_tester_dirnames(program,**kwargs)
    success : list[str] = []; failure : list[str] = []

    # if ( name_ext := re.search( r'^(.+)\.(.+)$',program ) ) is not None:
    #     programname,programext = name_ext.groups()
    #     run_config["programname"] = programname
    #     run_config["programext"]  = programext
    # else: error_abort( f"Can not parse <<{program}>> as name.ext",**kwargs )

    # programsrcdir    : str = os.getcwd()+"/"+programext
    # programbuilddir  : str = create_dir( "build",**kwargs )
    # prefixdir        : str = "" # for testing it's enough to have the result in `build'
    # prog_and_dirs : list[str] = [programname,programsrcdir,programbuilddir,prefixdir]

    #
    # Make compilation
    #
    output : OutputDict = \
        start_test_stage( "make compile",**{ **kwargs,"package":program, } )
    res : Optional[str] = get_value_from_loaded(
        make_build_script,[program,tester_dirnames],
        **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )
    return success,failure

    #
    # execution
    #
    output = start_test_stage( "exec",**{ **kwargs,"package":name,"installing":False, } )
    # are library dependencies satisfied
    process_execute( f"ldd {name}",**kwargs,**output )
    # run!
    if do_run:
        process_execute( f"./{name}",**kwargs,**output )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    return success,failure

####
#### Run bare application
####
def do_application_test(
        test_definition: str,**kwargs: Any, ) -> tuple[list[str], list[str]]:

    run_config : dict = test_definition_to_dict( "make",test_definition,**kwargs )
    testtitle : str = run_config["testtitle"]
    program : str = run_config["program"]
    scriptsdir : str = kwargs.get("startdir")+"/mpmscripts_"+program
    #tester_dirnames = get_tester_dirnames(program,**kwargs)
    success : list[str] = []; failure : list[str] = []

    #
    # execution
    #
    output = start_test_stage( "exec",**{ **kwargs,"package":program,"installing":False, } )
    # are library dependencies satisfied
    process_execute( f"ldd {program}",**kwargs,**output )
    # run!
    process_execute( f"./{program}",**kwargs,**output )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    return success,failure

#
# If no filters and no matches, accept.
# If testname matches a filter, discard.
# Next, if testname maches a match, accept
# default case: reject
# 
def test_match( testname : str,matching : str,filtering : str,**kwargs ) -> bool:
    # first the reject tests
    filters  : list[str] = filtering.lower().split(",")
    keywords : str       = kwargs.get("keywords","")
    for f in filters:
        if nonnull(f) and \
           ( re.search(f,testname.lower()) or re.search(f,keywords) ):
            trace_string( f"Test: {testname} rejected by filter: {f}",**kwargs )
            return False
    if isnull(matching):
        trace_string( f"Test: {testname} accepted by default",**kwargs )
        return True
    # accept if there are no matches
    matches  : list[str] = matching.lower().split(",")
    # otherwise only accept if satisfies specific match
    for m in matches:
        if nonnull(m) and \
           ( re.search(m,testname.lower()) or re.search(m,keywords) ):
            trace_string( f"Test: {testname} accepted by match: {m}",**kwargs )
            return True
    return False

def test_definition_to_dict( test_type : str,test_definition : str,**kwargs : Any ) -> dict:

    trace_string( f"Test type: {test_type}, definition={test_definition}",**kwargs )
    run_config : dict = parse_command( test_type,test_definition,**kwargs )
    for k,v in run_config.items():
        if type(v) is str:
            run_config[k] = v.lstrip(r'\\')
    trace_string( f"Test options: {run_config}",**kwargs )

    if ( package := package_names( **kwargs )[0] ) is not None:
        run_config["package"] = package
    else: error_abort( "Expected package name",**kwargs )

    if ( program  := run_config.get("program") ) is not None:
        program_clean : str = re.sub( '/','',program )
    else: error_abort( "Expecting program parameter",**kwargs )

    testtitle     = run_config.pop("title") # need to remove because we pass a new title below
    if ( note := run_config.get("note") ) is not None:
        testtitle = f"{testtitle}\n>>>> {note} <<<<"
    run_config["testtitle"] = testtitle
    cleantitle = clean_title( testtitle )
    run_config["scriptsdir"] = f"{os.getcwd()}/mpmscripts_exist_{cleantitle}"

    echo_string( f"\nTEST: {testtitle}",**kwargs )
    return run_config

#
# tester dirnames
#
def get_tester_dirnames( program : str,**kwargs ) -> DirNamesDict:
    if kwargs.get("noparse"):
        programname,programext = program,"bin"
    elif ( name_ext := re.search( r'^(.+)\.(.+)$',program ) ) is not None:
        programname,programext = name_ext.groups()
    else: error_abort( f"Can not parse <<{program}>> as name.ext",**kwargs )
    srcdir : str = os.getcwd()+"/"+programext
    dirnames : DirNamesDict = {
        "scriptsdir" : "mpmscripts", # VLE is this used? we have scripts dir in output
        "testdir"    : kwargs.get("testdir",srcdir),
        "srcdir"     : srcdir,
        "builddir"   : create_dir( "build",**kwargs ),
        "rundir"     : kwargs.get("rundir","build"),
        "prefix"     : "./",
        "prefixdir"  : "",
    }
    return dirnames

##
## Test driver
##

def do_tests( **kwargs: Any ) -> None:

    name,version =  package_names(**kwargs)
    extra : str = os.getenv( "REGRESSIONHEADEREXTRA","" )
    if package_version_available(name,version,**kwargs):
        print( f"""
================================================================
\nRegression testing: {name}/{version}{extra}\n
================================================================
        """,file=sys.stderr )
    else:
        print( f"""
Module {name}/{version} not available
        """,file=sys.stderr )
        return

    success,failure = can_load_module( f"module {name} loadability",f"{name}/{version}",**kwargs )
    if len(failure)>0:
        print( failure[0] ) ; return

    #
    # existence tests
    #
    if tests := kwargs.get( "EXISTENCETEST" ):
        for test in tests:
            if test_match( test,kwargs["match"],kwargs["filter"],**kwargs ):
                success,failure = do_existence_test( test,**kwargs )
                for s in success:
                    echo_string( f"    {s}",**kwargs, )
                for f in failure:
                    echo_string( f"    ERROR: {f}",**kwargs, )
            else: report_skipped_test( test,**kwargs )
    #
    # cmake tests
    #
    if tests := kwargs.get( "CMAKETEST" ):
        for test in tests:
            if test_match( test,kwargs["match"],kwargs["filter"],**kwargs ):
                success,failure = do_cmake_test( test,**kwargs )
                for s in success:
                    echo_string( f"    {s}",**kwargs, )
                for f in failure:
                    echo_string( f"    ERROR: {f}",**kwargs, )
            else: report_skipped_test( test,**kwargs )
    #
    # make tests
    #
    if tests := kwargs.get( "MAKETEST" ):
        for test in tests:
            if test_match( test,kwargs["match"],kwargs["filter"],**kwargs ):
                success,failure = do_make_test( test,**kwargs )
                for s in success:
                    echo_string( f"    {s}",**kwargs, )
                for f in failure:
                    echo_string( f"    ERROR: {f}",**kwargs, )
            else: report_skipped_test( test,**kwargs )
    #
    # run tests
    #
    if tests := kwargs.get( "RUNTEST" ):
        for test in tests:
            if test_match( test,kwargs["match"],kwargs["filter"],**kwargs ):
                success,failure = do_application_test( test,**kwargs )
                for s in success:
                    echo_string( f"    {s}",**kwargs, )
                for f in failure:
                    echo_string( f"    ERROR: {f}",**kwargs, )
            else: report_skipped_test( test,**kwargs )
    #
    # cmake variable tests
    #
    if tests := kwargs.get( "CMAKEVARTEST" ):
        for test in tests:
            if test_match( test,kwargs["match"],kwargs["filter"],**kwargs ):
                success,failure = do_cmakevar_test( test,**kwargs )
                for s in success:
                    echo_string( f"    {s}",**kwargs, )
                for f in failure:
                    echo_string( f"    ERROR: {f}",**kwargs, )
            else: report_skipped_test( test,**kwargs )

def report_skipped_test( test_definition : str,**kwargs : Any ) -> None:
    run_config : dict = parse_command( "skip",test_definition,**kwargs )
    title : str   = run_config.pop("title")
    echo_string( f"Skipping test: {title}",**kwargs )

##
## Lines from the grep file are added to success unconditionally
## This means it's up to the test to interpret these lines
## as containing the right thing or not
##
def add_grep_lines(
    grepfile: str,
    success: list[str],
    **kwargs: Any,
) -> list[str]:
    try:
        with open( grepfile,"r" ) as grep_out:
            for line in grep_out.readlines():
                line = line.strip("\n")
                success.append( f"grep output: {line}" )
    except:
        echo_warning( f"Can not find grep file: {grepfile}",**kwargs )
        pass
    return success

