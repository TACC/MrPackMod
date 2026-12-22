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
    parser.add_argument( 'file_to_test', nargs=1, help=f"file_to_test.c" )

    argument_list = shlex.split( f"{test_options}" )
    arguments  = parser.parse_args( argument_list )
    # convert argparse namespace to dictionary
    arguments_dict : dict = vars(arguments)
    arguments_dict["do_run"]  = arguments.run or arguments.run_in_dir
    arguments_dict["dirtype"] = arguments.dir
    arguments_dict["file_to_test"] = arguments.file_to_test[0]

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

    run_config : dict = test_definition_to_dict\
        ( "existence",test_definition,**{ **kwargs,"test_in_pkg_dir":True } )
    testtitle       : str = run_config["testtitle"]
    file_to_test    : str = run_config["file_to_test"]
    scriptsdirlocal : str = scriptsdir_local(**kwargs)
    scriptsdir      : str = kwargs.get("startdir")+f"/{scriptsdirlocal}_"+file_to_test

    success  : list[str] = []; failure  : list[str] = []

    run_config["chdir"]   = create_dir( "build",**kwargs ) ## ??
    existence_test_dict : dict[str,Any] = \
        { **kwargs,**run_config,'test_in_pkg_dir':True,'scriptsdir':scriptsdir }

    #
    # existence
    #
    package,dirtype,grep,executable = \
        run_config["package"],run_config["dirtype"],\
        run_config["grep"],run_config["executable"]
    fileargs : list[str] = [ package,dirtype,file_to_test,"",executable ] # grep,executable
    output : OutputDict = \
        start_test_stage( f"{testtitle}, existence test",**{ **kwargs,**run_config } )
    retval : Optional[str] = get_value_from_loaded(
        file_to_exist_script,fileargs,
        **{ **existence_test_dict,**output } )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # ldd
    #
    if run_config.get("ldd"):
        tester_dirnames : DirNamesDict = get_tester_dirnames\
            (file_to_test,
             **existence_test_dict )
        output = start_test_stage( "ldd",**{ **kwargs,"package":file_to_test } )
        res = get_value_from_loaded(
            ldd_script,[ file_to_test,tester_dirnames ],
            **{ **existence_test_dict,**output } )
        success,failure = end_test_stage( success,failure,output,**kwargs )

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
            [ file_to_test,dirnames ],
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
            file_to_test,dirnames,run_config.get("run_args"),run_config.get("run_value"),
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
    testtitle    : str           = run_config["testtitle"]
    cmakeopts    : Optional[str] = run_config.get("cmake_options")
    file_to_test : str           = run_config["file_to_test"]
    scriptsdirlocal : str = scriptsdir_local(**kwargs)
    scriptsdir      : str           = kwargs.get("startdir")+f"/{scriptsdirlocal}_"+file_to_test

    success : list[str] = []; failure : list[str] = []
    cmake_test_dict : dict[str,Any] = \
        { **kwargs,**run_config,'test_in_pkg_dir':False,'scriptsdir':scriptsdir }

    #
    # Cmake & compile
    #
    tester_dirnames = get_tester_dirnames(file_to_test,**cmake_test_dict)
    output : OutputDict = \
        start_test_stage(
            "cmake build and make",**{ **kwargs,"package":file_to_test } )
    res : Optional[str] = get_value_from_loaded(
        cmake_configure_script,
        [ file_to_test,{ **tester_dirnames,'cmakeopts':cmakeopts} ],
        **{ **cmake_test_dict,**output } )
    ## **{ **kwargs, **output, 'pkgconfig':"yes", 'cmakeconfig':"yes",'scriptsdir':scriptsdir } )
    failed : bool = ( res is not None ) and ( re.match( 'FAILURE',res ) is not None )
    if not failed:
        res = get_value_from_loaded(
            cmake_build_script,[ file_to_test,tester_dirnames ],
            **{ **kwargs,**output,'scriptsdir':scriptsdir } )
        failed = ( res is not None ) and ( re.match( 'FAILURE',res ) is not None )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # Check library dependencies satisfied & run
    #
    executable_to_test : str = re.sub( r'\.[^\.]+$','',file_to_test )
    output = start_test_stage( "ldd",**{ **kwargs,"package":executable_to_test } )
    res = get_value_from_loaded(
        ldd_script,[ executable_to_test,tester_dirnames ],
        **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    #
    # Run
    #
    if run_config.get("do_run"):
        success,failure = do_run_test(
            testtitle,
            executable_to_test,tester_dirnames,
            run_config.get("run_args"),
            run_config.get("test_value"),            
            success,failure,
            **{ **kwargs,**output,'scriptsdir':scriptsdir } )
    return success,failure

##
## test for cmake output;
## this does the configuration part of a cmake test
##
def do_cmakevar_test( test_definition: str, **kwargs: Any, ) -> tuple[list[str], list[str]]:

    # convert definition option to dict
    run_config : dict = test_definition_to_dict( "cmake",test_definition,**kwargs )

    # get test parameters
    testtitle    : str           = run_config["testtitle"]
    cmakeopts    : Optional[str] = run_config.get("cmake_options")
    file_to_test : str           = run_config["file_to_test"]
    grep         : str           = run_config.get("grep")
    scriptsdir   : str           = kwargs.get("startdir")+"/mpmscripts_"+file_to_test

    # settings for building, later overwritten for running
    dirnames = get_tester_dirnames(file_to_test,**kwargs)

    success : list[str] = []; failure : list[str] = []

    #
    # Cmake & compile
    #
    output : OutputDict = \
        start_test_stage(
            "cmake build and make",**{ **kwargs,"package":file_to_test } )
    res : Optional[str] = get_value_from_loaded(
        cmake_configure_script,
        [ file_to_test,{ **dirnames,'cmakeopts':cmakeopts,'grep':grep } ],
        **{ **kwargs, **output, 'pkgconfig':"yes", 'cmakeconfig':"yes",'scriptsdir':scriptsdir } )
    success,failure = end_test_stage( success,failure,output,**kwargs )

    return success,failure

def do_make_test(
        test_definition: str,**kwargs: Any, ) -> tuple[list[str], list[str]]:

    run_config : dict = test_definition_to_dict( "make",test_definition,**kwargs )
    testtitle : str = run_config["testtitle"]
    file_to_test : str = run_config["file_to_test"]
    scriptsdir : str = kwargs.get("startdir")+"/mpmscripts_"+file_to_test
    tester_dirnames = get_tester_dirnames(file_to_test,**kwargs)
    success : list[str] = []; failure : list[str] = []

    #
    # Make compilation
    #
    output : OutputDict = \
        start_test_stage( "make compile",**{ **kwargs,"package":file_to_test, } )
    res : Optional[str] = get_value_from_loaded(
        make_build_script,[file_to_test,tester_dirnames],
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

    run_config   : dict = test_definition_to_dict( "make",test_definition,**kwargs )
    testtitle    : str = run_config["testtitle"]
    file_to_test : str = run_config["file_to_test"]
    scriptsdir   : str = kwargs.get("startdir")+"/mpmscripts_"+file_to_test
    tester_dirnames = get_tester_dirnames(file_to_test,**kwargs)
    success : list[str] = []; failure : list[str] = []

    #
    # Make compilation
    #
    output : OutputDict = \
        start_test_stage( "make compile",**{ **kwargs,"package":file_to_test, } )
    res : Optional[str] = get_value_from_loaded(
        make_build_script,[file_to_test,tester_dirnames],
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
    file_to_test : str = run_config["file_to_test"]
    scriptsdir : str = kwargs.get("startdir")+"/mpmscripts_"+file_to_test
    success : list[str] = []; failure : list[str] = []

    #
    # execution
    #
    output = start_test_stage( "exec",**{ **kwargs,"package":file_to_test,"installing":False, } )
    # are library dependencies satisfied
    process_execute( f"ldd {file_to_test}",**kwargs,**output )
    # run!
    process_execute( f"./{file_to_test}",**kwargs,**output )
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

    if ( file_to_test  := run_config.get("file_to_test") ) is not None:
        file_to_test_clean : str = re.sub( '/','',file_to_test )
    else: error_abort( "Expecting file_to_test parameter",**kwargs )

    testtitle     = run_config.pop("title") # need to remove because we pass a new title below
    if ( note := run_config.get("note") ) is not None:
        testtitle = f"{testtitle}\n>>>> {note} <<<<"
    run_config["testtitle"] = testtitle
    cleantitle = clean_title( testtitle )
    # this does not belong here
    # run_config["scriptsdir"] = f"{os.getcwd()}/mpmscripts_{test_type}_{cleantitle}"

    echo_string( f"\nTEST: {testtitle}",**kwargs )
    trace_string( f" .. test definition as dict: {run_config}",**kwargs )
    return run_config

#
# tester dirnames
#
def get_tester_dirnames( program : str,**kwargs ) -> DirNamesDict:
    package : str = package_names( **kwargs )[0]
    if kwargs.get("noparse"):
        programname,programext = program,"bin"
    elif ( name_ext := re.search( r'^(.+)\.(.+)$',program ) ) is not None:
        programname,programext = name_ext.groups()
    else: error_abort( f"Can not parse <<{program}>> as name.ext",**kwargs )
    builddir : str = create_dir( "build",**kwargs )
    testdir  : str = \
        dir_variable( package,kwargs.get("dir","dir") ) if kwargs.get("test_in_pkg_dir") \
        else builddir
    dirnames : DirNamesDict = {
        "scriptsdir" : "mpmscripts", # VLE is this used? we have scripts dir in output
        "testdir"    : testdir,
        "srcdir"     : os.getcwd()+"/"+programext,
        "builddir"   : builddir,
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

# ## VLE
# ## this one doesn't seem to be used....
# def do_ldd_test(
#         title : str,
#         fileargs : list[str,str,str],
#         # package : str, dirtype : str, program : str,
#         success : list[str],failure : list[str],**kwargs : Any,
#         ) -> tuple[list[str],list[str]]:

#     package,dirtype,program = fileargs
#     program_clean : str = re.sub( '/','',program )
#     output : OutputDict = \
#         start_test_stage( f"{title}, ldd test", **{ **kwargs, "package":program_clean }, )
#     dirnames : DirNamesDict = {
#         "scriptsdir":output["logdir"],
#         "srcdir":kwargs.get("startdir",".")+"/"+dirtype,
#         "builddir":create_dir( "build",**kwargs ),
#         "prefixdir":os.getenv( dir_variable(package,dirtype) )
#     }
#     res : Optional[str] = get_value_from_loaded(
#         ldd_script,[program,dirnames],**{ **kwargs,**output } )
#     success,failure = end_test_stage( success,failure,output,**kwargs )
#     return success,failure

