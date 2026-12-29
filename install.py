################################################################
####
#### install.py
#### install functions for post-install actions and module files;
#### build-system specific code lives in install_<system>.py
####
################################################################

import os
import re
import stat
from typing import Any, Optional

from MrPackMod.basics  import echo_string,trace_string,error_abort,\
    nonnull,nonzero_keyword
from MrPackMod.names import modulefile_path,module_name_and_version,\
    DirNamesDict,prefixdir_name,get_dir_names
from MrPackMod.process import get_value_from_loaded
from MrPackMod.testing import start_test_stage,end_test_stage,OutputDict,\
    test_proper_prerequisites

##
## These scripts are not used here,
## but now they can be import from install.py
##
from MrPackMod.install_cmake     import cmake_configure_script,cmake_build_script
from MrPackMod.install_autotools import autotools_configure_script,autotools_build_script
from MrPackMod.install_meson     import meson_configure_script,meson_build_script
from MrPackMod.install_scons     import scons_configure_script,scons_build_script
from MrPackMod.install_make      import make_configure_script,make_build_script
from MrPackMod.install_pip       import pip_configure_script,pip_build_script
from MrPackMod.install_petsc     import petsc_configure,petsc_build

################################################################
####
#### Post-install stuff
####
################################################################

def needs_post_install( **kwargs : dict[str,Any] ) -> bool:
    return \
        nonzero_keyword("CPTOINSTALLDIR",**kwargs) is not None \
        or \
        nonzero_keyword("LINKLIB64toLIB",**kwargs) is not None \
        or \
        nonzero_keyword("CPLIBtoLIB64",**kwargs) is not None \
        or \
        nonzero_keyword("POSTINSTALL",**kwargs) is not None

def post_install_actions_script( plist : DirNamesDict,**kwargs : dict[str,Any] ) \
        -> tuple[str,str]:
    # if we get here, we already know there are actions
    script : str = ""
    srcdir,prefixdir = plist["srcdir"],plist["prefixdir"]
    if ( cptoinstall := nonzero_keyword( "CPTOINSTALLDIR",**kwargs ) ) is not None:
        trace_string( f"Extra cp from srcdir={srcdir} to prefix={prefixdir}: {cptoinstall}",
                      **kwargs )
        script += f"""
if [ -d "{prefixdir}/{cptoinstall}" ] ; then
    echo FAILURE: cptoinstall={cptoinstall} already exists in prefix
    exit 1
fi
echo "Copying <<{cptoinstall}>> from srcdir={srcdir} to prefix={prefixdir}"
cd {srcdir}
cp -r {cptoinstall} {prefixdir}
report_success_failure "copy succeeded" "copy failed"
        """
    ##
    ## Tricky! In p4est there is both lib/lib64
    ## but the pc files refer to the lib director,
    ## while the lib files are in lib64.
    ## Hence: first cp lib64/*.lib to lib/ then link the two together
    ##
    if ( cplibib := nonzero_keyword("CPLIB64toLIB",**kwargs) ) is not None:
        trace_string( "Copying lib64 to lib",**kwargs )
        script += f"""
echo "Copying lib64 to lib"
cd {prefixdir}
cp -r lib64/* lib/
"""
    if ( linkliblib := nonzero_keyword( "LINKLIBtoLIB64",**kwargs ) ) is not None:
        trace_string( "Linking lib to lib64",**kwargs )
        script += f"""
echo "Linking lib to lib64, any previous lib64 is first erased"
cd {prefixdir}
rm -rf lib64
ln -s lib lib64
"""
    ##
    ## linking lib64 to lib is needed for netcdf
    ##
    if ( linkliblib := nonzero_keyword( "LINKLIB64toLIB",**kwargs ) ) is not None:
        trace_string( "Linking lib64 to lib",**kwargs )
        script += f"""
echo "Linking lib64 to lib, any previous lib is first erased"
cd {prefixdir}
rm -rf lib
ln -s lib64 lib
"""

    if ( postinstall := nonzero_keyword("POSTINSTALL",**kwargs) ) is not None:
        trace_string( f"Post install action: {postinstall}",**kwargs )
        script += f"\n{postinstall}\n"
        
    return script,"Post-install actions"

def post_install_actions( **kwargs ) -> Optional[str]:
    output : OutputDict = \
        start_test_stage( "actions",**kwargs )
    retval : Optional[str] = get_value_from_loaded(
        post_install_actions_script,get_dir_names(**kwargs),**{ **kwargs,**output} )
    success,failure = end_test_stage( [],[],output,**kwargs )
    return retval
    
def recursive_rx( path: str ) -> None:
    perm_dir = stat.S_IRUSR + stat.S_IWUSR + stat.S_IXUSR \
        + stat.S_IRGRP + stat.S_IXGRP \
        + stat.S_IROTH + stat.S_IXOTH
    perm_file = perm_dir

    # Change permissions for the top-level folder
    os.chmod(path, perm_dir )

    for root, dirs, files in os.walk(path):
        # set perms on sub-directories  
        for momo in dirs:
            os.chmod(os.path.join(root, momo), perm_dir )
        # set perms on files
        for momo in files:
            os.chmod(os.path.join(root, momo), perm_file )

def public_installation( **kwargs: Any ) -> None:
    prefixdir = prefixdir_name( **kwargs )
    echo_string( f"Chmod rx prefixdir={prefixdir}",**kwargs )
    recursive_rx(prefixdir)

def write_module_file( **kwargs: Any ) -> tuple[ list[str],list[str] ]:
    from  MrPackMod import  modulefile
    # we don't actually use the process that's created here;
    # module versions are found in a separate process_execute 
    output = start_test_stage(
        "module",
        **{ **kwargs,"linedisplay":trace_string, } )

    #
    # module contents
    #
    help_string   = modulefile.module_help_string ( **kwargs,**output )
    pkg_info      = modulefile.package_info       ( **kwargs,**output )
    path_settings = modulefile.path_settings      ( **kwargs,**output )
    system_paths  = modulefile.system_paths       ( **kwargs,**output )
    if nonnull( vars := modulefile.extra_vars( **kwargs,**output ) ):
        modvars : str = f"\n{vars}"
    else: modvars = ""
    if nonnull( depends := modulefile.dependency_clauses( **kwargs,**output ) ):
        depends = f"\n{depends}"
    else: depends = ""

    #
    # write
    #
    modulefilepath,existing = modulefile_path( **kwargs )
    _,moduleversion = module_name_and_version( **kwargs )
    # maybe create moduledir
    if not ( hasdir := os.path.isdir(modulefilepath) ):
        if existing:
            error_abort( f"Module specified as add-able, but does not exist: {modulefilepath}",**kwargs )
        else:
            echo_string( f"First ensure module dir: {modulefilepath}",**kwargs )
            # create directories recursively
            os.makedirs( modulefilepath,exist_ok=True )
    # now write
    modulefilefullname : str = f"{modulefilepath}/{moduleversion}.lua"
    echo_string( f"Writing modulefile: {modulefilefullname}" )
    with open( modulefilefullname,"w" ) as lua_out:
        modulecontents = f"""\
{help_string}

{pkg_info}

{path_settings}

{system_paths}{modvars}{depends}
"""
        trace_string( f"Module contents:\n{modulecontents}",**kwargs )
        lua_out.write( modulecontents )
    success,failure = end_test_stage( [],[],output,**kwargs )
    return success,failure

def public_module( **kwargs: Any ) -> None:
    modulefilepath,_ = modulefile_path( **kwargs )
    trace_string( f"Chmod rx modulefilepath={modulefilepath}",**kwargs )
    recursive_rx(modulefilepath)

##
## This calls all but the petsc install scripts;
## return is a value, or SUCESS or FAILURE
##
def general_configure( system : str,script : Any,**kwargs: Any ) -> str:
    if re.match( "FAILURE", ( properness := test_proper_prerequisites( **kwargs ) ) ):
        error_abort( f"Can not configure due to:\n{properness}",**kwargs )
    # output : OutputDict = \
    #     start_test_stage( f"{system} configure",**kwargs, )
    retval : str = get_value_from_loaded(
        script,[ "",get_dir_names(**kwargs) ],
        **kwargs )
    # success,failure = end_test_stage( [],[],output,**kwargs )
    return retval

def general_build( system : str,script : Any,**kwargs: Any ) -> Optional[str]:
    if nonzero_keyword("noinstall",**kwargs):
        return "No installation needed"
    output : OutputDict = \
        start_test_stage( f"{system} build",**kwargs, )
    retval : Optional[str] = get_value_from_loaded(
        script,[ "",get_dir_names(**kwargs) ],
        **{ **kwargs,**output, } )
    success,failure = end_test_stage( [],[],output,**kwargs )
    return retval
    
