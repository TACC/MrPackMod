################################################################
#### driver.py
#### top level mpm function executing the commandline actions
################################################################

import argparse
import os
import pdb
import re
import sys
from typing import Any,Optional

from MrPackMod.config import read_config,derived_setting_triggers
from MrPackMod import download
from MrPackMod import info 
from MrPackMod import install
from MrPackMod import names 
from MrPackMod.process import process_initiate,process_terminate,process_execute
from MrPackMod.basics  import echo_string,echo_warning,error_abort,trace_string,\
    nonnull, nonzero_keyword, zero_keyword,\
    ModuleLoadStrategy
from MrPackMod.error   import abort_on_failure_result
from MrPackMod.testing import test_proper_prerequisites,test_prerequisites_loaded,\
    report_success_failure
from MrPackMod import regression

def screen_report_action( action: str, **kwargs: Any ) -> None:
    print( f"""
================================================================
====
==== Action: {action}
====
================================================================
    """,file=sys.stderr)

def mpm( parser: argparse.ArgumentParser, **actionsdict: dict[str,list[str]] ) -> None:
    arguments = parser.parse_args()
    configfile   = arguments.configuration
    dependencies = arguments.dependencies
    find_string  = arguments.find_string
    jcount       = arguments.jcount
    tracing      = arguments.trace
    command_arguments = arguments.args

    ##
    ## what actions are we performing?
    ##
    actions = arguments.actions
    if len(actions)==0:
        parser.print_help(); sys.exit(0)
    if tracing:
        print( f"Actions: {actions}" )
    file_actions      : list[str] = actionsdict.get("file_actions")
    info_actions      : list[str] = actionsdict.get("info_actions")

    #
    # set initial configuration
    #
    configuration: dict[str, Any] = {
        'MODULES':"", 'mode':"seq",
        'PACKAGE':"all", 'PACKAGEVERSION':"",
        'tracing':tracing,
        'exports':[], # vars to set before cmake/configure call
        'unsets':[],  # vars that should not be set, like PETSC_DIR
        'logfiles':{}, # name,handle pairs
        'startdir':os.getcwd(), 
        'scriptdir':os.getcwd(), # VLE confusing name, abandon in favor of `startdir'?
        'nowarn' : any( [ action in [ "clean","configurelog","dependencies",
                                      "actions", "url", "show", "test",
                                      "modules", "public", "version",
                                      "download", "unpack", "clone", "pull",
                                      "prerequisitesinstall", # this only needs the MODULE line
                                     ]
                          for action in actions ] ) or len(actions)==0,
    }

    # VLE this call generates a spurious blank line
    trace_string( f"Reading configuration {configuration}",**configuration )
    read_config( configuration,configfile,
                 # test_stage mechanism is used here, but is missing some info
                 # so we set dummy values

                #
                 # only create a home directory for installation actions,
                 # not testing
                 no_home           = any( [ a in actions for a in ["regression","version",] ] ),
                 #
                 # only read the configuration header for file actions
                 # such as download
                 #
                 skip_build_config = any( [ a in file_actions for a in actions ] ),
                 #
                 # no 'note' output and such
                 # when only debiting useful information
                 # or utility actions
                 #
                 silentread        = any( [ a in info_actions for a in actions ]
                                          + [ "clean" ]),
                )
    # make sure we have triggered derived settings
    if not any( [ nonnull(configuration.get(key)) for key in derived_setting_triggers ] ):
        raise Exception( f"Need to have any of {derived_setting_triggers}" )
    # take care of jcount, dependencies, tracing
    # VLE this seems ad-hoc
    for arg,val in [ ["jcount",jcount], ["tracing",tracing], ["dependencies",dependencies], ]:
        configuration[arg] = val
    for action in actions:
        if tracing:
            print( f"Action: {action}" )
        if action=="help":
            parser.print_help(); sys.exit(0)
        elif action=="config":
            sys.exit(0)
        returnvalue : str = mpm_action( action,arguments,**{ **configuration,**actionsdict } )
        if returnvalue.startswith("FAILURE"):
            return returnvalue

def mpm_action( action : str,arguments,**configuration ) -> str:
    # what are the possible actions
    file_actions    : list[str] = configuration.get( "file_actions",[] ) 
    build_actions   : list[str] = configuration.get( "build_actions",[] )
    context_actions : list[str] = configuration.get( "context_actions",[] )
    info_actions    : list[str] = configuration.get( "info_actions",[] )
    package_actions : list[str] = configuration.get( "package_actions",[] )
    utility_actions : list[str] = configuration.get( "utility_actions",[] )
    
    returncode : str = "SUCCESS"
    # informative
    if action=="actions":
        print( f"""\
file_actions: {file_actions}
build_actions   : {build_actions}
context_actions : {context_actions}
info_actions    : {info_actions}
package_actions : {package_actions}
utility_actions : {utility_actions}
""" ) ; sys.exit(0)
    # Auxiliary actions
    elif action in ["dependencies","modules",]:
        print( configuration['MODULES'] )
    elif action=="find_string":
        if args := nonnull( arguments.args ):
            srcdir = names.srcdir_name( **configuration )
            process_execute\
                ( f"find {srcdir} -type f -exec grep "+arguments.args+" {} \\; -print",
                  **configuration )
        else:
            echo_string( f"WARNING: find_string command needs --args",**configuration )
    elif action=="list":
        info.list_installations( **configuration )
    elif action=="show":
        displayvar : str = arguments.displayvar
        try:
            print( configuration[displayvar] )
        except:
            print( f"No configuration variable: {displayvar}" )
    ##
    ## By category
    ##
    elif action in info_actions:
        package_action( action, **configuration )
    elif action in package_actions:
        scriptsdirlocal : str = names.scriptsdir_local(**configuration)
        scriptsdir : str = configuration.get("startdir",".")+f"/{scriptsdirlocal}_package"
        package_action( action, **{ **configuration,'scriptsdir':scriptsdir } )
    elif action in file_actions:
        scriptsdirlocal = names.scriptsdir_local(**configuration)
        install_options : dict = {
            "immediate_output":False,
            "moduleloadstrategy":ModuleLoadStrategy.none,
            "without_context":True,
            "scriptsdir":configuration.get("startdir",".")+f"/{scriptsdirlocal}_{action}",
        }
        file_action( action,**{ **configuration,**install_options } )
    # build stuff
    elif action=="install":
        prelimtesting : bool = True
        for a in ["test", "configure","build","module","public",]:
            screen_report_action(a,**configuration )
            returncode = mpm_action(
                a,arguments,**{ **configuration,'prelimtesting':prelimtesting } )
            prelimtesting = False
            if returncode.startswith("FAILURE"):
                print( """\nInstallation aborted\n""",file=sys.stderr )
                break
    elif action=="prerequisitesinstall":
        prerequisites_action( **configuration )
    elif action in [ "configure", "build", "public", ]:
        scriptsdirlocal = names.scriptsdir_local(**configuration)
        scriptsdir = configuration.get("startdir",".")+f"/{scriptsdirlocal}_"+configuration.get("PACKAGE")
        install_options = {
            "immediate_output":True,
            "moduleloadstrategy":ModuleLoadStrategy.prerequisites,
            "scriptsdir":scriptsdir,
        }
        if configuration.get( "prelimtesting",True ):
            abort_on_failure_result(
                test_prerequisites_loaded( **{ **configuration,"scriptsdir":scriptsdir, } ),
                **{ **configuration,'notraceback':True} )
            abort_on_failure_result(
                test_proper_prerequisites( **{ **configuration,"scriptsdir":scriptsdir, } ),
                **{ **configuration,'notraceback':True} )
        success : list[str] = []
        failure : list[str] = []
        if action=="configure":
            returncode = configure_action( **{ **configuration,**install_options } )
        elif action=="build":
            returncode = build_action( **{ **configuration,**install_options } )
            if not returncode.startswith("FAILURE"):
                install_options["moduleloadstrategy"] = ModuleLoadStrategy.none
                if install.needs_post_install(
                        **{ **configuration,**install_options} ):
                    ## VLE check if this is indeed a result string
                    returncode = install.post_install_actions(
                        **{ **configuration,**install_options} )
        elif action=="public":
            install_options["moduleloadstrategy"] = ModuleLoadStrategy.package
            install.public_installation( 
                **{ **configuration,**install_options } )
            if zero_keyword( "NOMODULE",**configuration ):
                install.public_module( 
                    **{ **configuration,**install_options } )
    elif action=="module" and zero_keyword( "NOMODULE",**configuration ):
        scriptsdirlocal = names.scriptsdir_local(**configuration)
        install_options = {
            "immediate_output":False,
            # VLE we need to be able to get the version of prereqs
            # for dependency clauses. Do we also need to be able to
            # load the package itself?
            "moduleloadstrategy":ModuleLoadStrategy.prerequisites, #package
            'scriptsdir':configuration.get("startdir",".")+f"/{scriptsdirlocal}_module",
        }
        success,failure = install.write_module_file(
            **{ **configuration,**install_options } )
        report_success_failure( success,failure )
    elif action=="clean":
        clean_targets : str = \
            "*~ a.out *.log logfiles mpmscripts* *.out build* __pycache__"
        if targets := nonzero_keyword( "CLEANTARGET",**configuration ):
            for t in targets:
                clean_targets += " "+t
        os.system( f"rm -rf {clean_targets}" )
    elif action=="regression":
        package : str = str( configuration.get("PACKAGE") ) # str only for mypy
        install_options = {
            "immediate_output":False,
            "moduleloadstrategy":ModuleLoadStrategy.all,
            "scriptsdir":None,
        }
        regression.do_tests\
            ( match=arguments.match,filter=arguments.filter,
              **{ **configuration,**install_options } )
    else:
        if action in build_actions+context_actions+package_actions+utility_actions:
            error_abort( f"Action promised in help but not implemented: {action}", **configuration )
        else:
            error_abort( f"Unknown action: {action}",**configuration )
    return returncode

def file_action( action : str,**kwargs : dict[str,Any] ) -> None:
    if action=="download":
        download.download_from_url(
            **{ **kwargs,"immediate_output":True, } )
        #
        # and also unpack
        #
        srcdir_local = names.srcdir_local_name( **kwargs )
        download.unpack_from_url(
            **{ **kwargs,'srcdir':srcdir_local, } )
    elif action in [ "unpack", "untar", ]:
        srcdir_local = names.srcdir_local_name( **kwargs )
        download.unpack_from_url(
            **{ **kwargs,'srcdir':srcdir_local, } )
    elif action in ["retar", "betar", ]:
        download.retar_to_standard_name(**kwargs )
    elif action in [ "clone","pull" ]:
        download.clone_or_pull( **{ **kwargs,'gitaction':action } )
    else: error_abort( f"Unimplemented file action: {action}",**kwargs )

def package_action( action : str,**kwargs : dict[str,Any] ) -> str:
    returncode : str = "SUCCESS: action {action} succeeded"
    if action=="package":
        print( kwargs.get("PACKAGE","PACKAGE variable not set") )
    elif action=="version":
        v = kwargs["PACKAGEVERSION"]
        if nonnull(v):
            print( v )
        else : print( "default" )
    elif action=="url":
        if url := kwargs.get("URL"): print( url )
        if url := kwargs.get("CODEURL"): print( url )
        if url := kwargs.get("SOFTWAREURL"): print( url )
        if url := kwargs.get("DOCURL"): print( url )
    elif action=="test":
        scriptsdirlocal = names.scriptsdir_local(**kwargs)
        install_options : dict = {
            "immediate_output":False,
            "moduleloadstrategy":ModuleLoadStrategy.none,
            "scriptsdir":kwargs.get("startdir",".")+f"/{scriptsdirlocal}_test",
        }
        returncode = test_proper_prerequisites(
            installing=False,**{ **kwargs,**install_options } )
        print( f"Test action result: {returncode}" )
    elif action=="configurelog":
        logfile = info.configurelog_name( **kwargs, )
        print( logfile )
    elif action=="logfiles":
        error_abort( "logfiles action not implemented",**kwargs )
    elif action=="srcdir":
        print( names.srcdir_name(**kwargs) )
    elif action=="builddir":
        print( names.builddir_name(**kwargs) )
    elif action=="prefixdir":
        print( names.prefixdir_name(**kwargs) )
    else:
        error_abort( f"Unimplemented package action: {action}",**kwargs )
    return returncode

def configure_action( **kwargs : Any ) -> Optional[str]:
    if ( system := kwargs.get("BUILDSYSTEM") ) is None:
        error_abort( f"No BUILDSYSTEM defined in:\n{kwargs}",**kwargs )
    system = system.lower()
    scripts : dict[str,Any] = {
        "cmake":install.cmake_configure_script,
        "autotools":install.autotools_configure_script,
        "make":install.make_configure_script,
        "meson":install.meson_configure_script,
        "pip":install.pip_configure_script,
        "scons":install.scons_configure_script,
    }
    if system in [ "cmake", "autotools", "make", "meson", "pip", "scons", ]:
        return install.general_configure( system,scripts[system],**kwargs )
    elif system == "petsc":
        return install.petsc_configure( **kwargs )
    else: raise Exception( f"Can only configure for {scripts.keys()}, not: {system}" )

def build_action( **kwargs : Any ) -> Optional[str]:
    if ( system := kwargs.get("BUILDSYSTEM") ) is None:
        error_abort( f"No BUILDSYSTEM defined in:\n{kwargs}",**kwargs )
    system = system.lower()
    scripts : dict[str,Any] = {
        "cmake":install.cmake_build_script,
        "autotools":install.autotools_build_script,
        "make":install.make_build_script,
        "meson":install.meson_build_script,
        "pip":install.pip_build_script,
        "scons":install.scons_build_script,
    }
    if system in [ "cmake", "autotools", "make", "meson", "pip", "scons", ]:
        return install.general_build( system,scripts[system],**kwargs )
    elif system == "petsc":
        return install.petsc_build( **kwargs )
    else: raise Exception\
        ( f"Can only build for {scripts.keys()} not: {system}" )

def prerequisites_action( **kwargs : Any ) -> None:
    return
