# MrPackMod: Package installer with LMod integration

Copyright Victor Eijkhout 2025-2026

Usage:

``` 
mpm.py [ -c Configuration ] [ -t ] actions
```

where actions: `test download unpack configure build module public`, 
or `install` for `configure build module`.
This can download, configure, install a package, 
and generate LMod modules.

## Environment

To do anything with MrPackMod, some environment variables need to be set:

- `PACKAGEROOT`: this is where sources are downloaded
- `INSTALLROOT`: location where packages are installed
- `MODULEROOT`: location where module files are installed

For MrPackMod to be found itself, the `mpm.py` needs to be on the path, and the MrPackMod directory needs to be on the python path:

```
export PATH=/home/you/pythonstuff/MrPackMod:$PATH
export PYTHONPATH=/home/you/pythonstuff
```

## Configuration file

By default, `mpm` looks for a file `Configuration`, but the `-c` option
allows you to specify another name.
The configuration file contains lines:

```
# comment
key = value
```

Typical keys are

```
# package name in lowercase!!!
PACKAGE = somepackage
PACKAGEVERSION = 1.0.0
ABOUT = This package is for something
CATEGORY = application, cool science
DOWNLOADURL = https://github.com/SomePackage/v${PACKAGEVERSION}.tar.gz
MODE = mpi

BUILDSYSTEM = cmake

CMAKEFLAGS = \
 -D FOO=ON \
 -D BAR=OFF
```

Each keyword can later be used as a macro,
as is illustrated here for `PACKAGEVERSION`.

A line can be continued by escaping the line end. 
Please don't continue a comment line with a non-comment
or the other way around.

There is a modest conditional facility:

```
SYSTEM!=legacy SETTING=OFF
SYSTEM==legacy SETTING=OFF
```

with equality and inequality the only available tests.
Both sides of the comparison can be literal or configuration keys.

### Clause override

Any variable declared in the configuration, or ones that are built-in like `SYSTEM`, can be overriden by environment variables:

```
PACKAGEVERSION=1.1.1 mpm.py install
```


### Clause sequencing

While many clauses can come in any order, there are some limitations.

- The `MODE` variable is used in generating log files, so it needs to come fairly high up in the configuration.
- The `BUILDSYSTEM` variable is likewise special. Global information and value pertaining to download and cloning need to come before this: if a download/repo-related action is required, the configuration after `BUILDSYSTEM` is skipped.

Typically the sequence of global information, `MODE`, `BUILDSYSTEM`, build-related clauses, works best.

### Configuration include files

If you have multiple configurations (for instance cpu & gpu variants)
that have mnany settings in common, you can use an `include` directive:

```
include Configuration.common
```

There are more file directives:

- `abort` will abort the MrPackMod process. Example:

```
COMPILER=gcc abort This package can not be compiled with GCC
```

- `exit` and `return` finish processing the configuration file,
and return to any outer calling configuration, respectively.
- `note` can be used for writing notes to the screen. This is ignored for informative commands such as `url, version`.

## Global settings

The MrPackMod system relies on a couple of global variables. 

- `SYSTEM` : this is used for path generation in case you have multiple systems on a shared file system
- `COMPILER `, `COMPILER_VERSION`, `MPI`, `MPI_VERSION` : these are mostly used for module path generation.
 
Certain environment variables can be overriden in the configuration file (see above):

- `PACKAGEROOT` : packages are downloaded and unpacked in `${PACKAGEROOT}/${PACKAGENAME}`; override this with the `DOWNLOADPATH` setting.
  The packageroot is also used as the default location of any builddirectory; override this with `BUILDDIRROOT`.
  (At TACC it might be an idea to set this to `$SCRATCH/build` or so.)
- `INSTALLROOT` : the package is installed in `${INSTALLROOT}/installation-${PACKAGE}-${EXTENSION}` where the extension is compound of system, compiler, mpi.
  Override this whole path with `INSTALLPATH`.
- `MODULEROOT` : this is used to build up the `${MODULEROOT}/{Core,Compiler,MPI}/et/cetera` path as in the LMod documentation.
  Override the whole of this path with `MODULEDIR`.

These can be set through a file called `.mrpackmodrc`, which is searched in 1) the current directory 2) one level back, 
to accomodate the case where you have one large "software" directory with each package a subdirectory, and
3) your home directory. 

On TACC systems these settings can be set through environment variables (!!!this needs to be generalized!!!):

- `TACC_SYSTEM` : for the `SYSTEM` setting
- `TACC_FAMILY_COMPILER `, `TACC_FAMILY_COMPILER_VERSION`, `TACC_FAMILY_MPI`, `TACC_FAMILY_MPI_VERSION` : for the `COMPILER` and `MPI` settings.

Certain environment variables can be overriden:

- `PACKAGEROOT` : packages are downloaded and unpacked in `${PACKAGEROOT}/${PACKAGENAME}`; override this with the `DOWNLOADPATH` setting.
  The packageroot is also used as the default location of any builddirectory; override this with `BUILDDIRROOT`. (!!!not yet implemented!!!)
- `INSTALLROOT` : the package is installed in `${INSTALLROOT}/installation-${PACKAGE}-${EXTENSION}` where the extension is compound of system, compiler, mpi.
  Override this whole path with `INSTALLPATH`.
- `MODULEROOT` : this is used to build up the `${MODULEROOT}/{Core,Compiler,MPI}/et/cetera` path as in the LMod documentation.
  Override the whole of this path with `MODULEDIR`.
  
## Downloading

The `DOWNLOADURL` setting is used in the `download` action. It supports `tgz`, `tar.gz`, `xz`, and `zip` extensions. 
This URL typically contains the compulsory `PACKAGEVERSION` setting.

The `download` action includes a subsequent `unpack` action:
this  unpacks the downloaded file and renames the result to a standard naming scheme of
`${PACKAGE}-${PACKAGEVERSION}`.
By itself, `unpack` can refresh the source directory from the 
(renamed) tar file, without a need for downloading.

The `retar` action packs up the unpacked and renamed directory to 
`${PACKAGE}-${PACKAGEVERSION}.tgz`. This is useful in an `rpmbuild` context.

If you supply a `GITREPO` setting, the `clone` action
will get this repo.

## Configure

The `BUILDSYSTEM` setting can be:

- `cmake` or `autotools`, each with some specific flags;
- or `make` for packages that are stuck in the 1980s,
- or `pip` for python packages,
- or `meson`.
- The setting `petsc` exists, only for the PETSc package.

Corresponding to the build system,
the `CMAKEFLAGS` and `CONFIGUREFLAGS` settings are used.
These should be used for package-specific options;
a number of standard options are already provided.

- CMake uses a number of default flags such as:
  - `-D CMAKE_BUILD_TYPE=RelWithDebInfo`. Override this with `CMAKEBUILDTYPE`.
  - `-D BUILD_SHARED_LIBS=ON`. Override this with a nonzero value for `BUILDSTATICLIBS`.
  - use `CMAKESUBDIR` if the `CMakeLists.txt` is in a subdirectory.
- Autotools looks for `configure`, `configure.ac`, `autogen.sh` and treats them accordingly. Further settings:
  - `CONFIGURESUBDIR` indicates that the configure script is in a subdirectory;
  - By default an option `--prefix=/install/dir` is used.
    If your package uses `-prefix` or so (pdtoolkit), specify `PREFIXOPTION = -prefix` and such.

CMake will do the configuration in a builddirectory that is created alongside the source directory.
Override this with the `BUILDDIRROOT` setting.

Autotools will do the configuration in the source directory; 
packages that support a separate builddirectory can use the `CONFIGINBUILDDIR` setting.

Pip: In case your system has an old `pip`, 
you can set the `PIP` environment variable and can call

```PIP=/opt/local/pip3 mpm.py install```

## Building

After configuration, `make && make install` is done in the builddirectory, for which see the previous point.
The `make` is parallel, using the `JCOUNT` setting.
A target can be specified with `MAKEBUILDTARGET` (enzo).
The setting `EXTRABUILDTARGETS` is used in a second `make` call (sqlite).

The target `POSTINSTALL` can contain a commandline to execute
after installation is finished. 
You probably need the macro `${SRCDIR}` in this line.
Example: remove the petsc build in the source tree:

```
POSTINSTALL = cd ${SRCDIR} && rm -rf ${PACKAGEVERSION}*
```

## Module

Prerequisite modules are given as

```
MODULES = zlib hdf5
```

where optionally version numbers can be attached: `hdf5/<2` or `hdf5/1.>12`.
The `configure` and `build` actions test for these modules to be loaded
and their `DIR/INC/LIB` variables to have correct values.
Example: if `TACC_MYPACKAGE_INC` is set, it is tested
whether the value is an existing directory.

The prerequisite modules can be constructed piecemeal:

```
COMPILER==gcc MODULES += mkl
```

(In addition to `+=`, there is also `*=` which 
performs string concatenation without any spaces.

### Module file

An LMod module file `${MODULENAME}/${PACKAGEVERSION}.lua` is generated on an automatically generated path, 
following the guidelines of the Lmod documentation.
The path depends on the `MODE` setting:

- `core` : `${MODULEROOT}/Core`.
- `seq` or `omp` : `${MODULEROOT}/Compiler/${TACC_FAMILY_COMPILER}/${TACC_FAMILY_COMPILER_VERSION}`
- `mpi` or `hybrid` : `${MODULEROOT}/MPI/${TACC_FAMILY_COMPILER}/${TACC_FAMILY_COMPILER_VERSION}/${TACC_MPI_FAMILY}/${TACC_MPI_FAMILY_VERSION}`

Here `MODULENAME` is `PACKAGE`, unless the setting `MODULENAME` is explicitly used;
see for instance `MODULENAME = phdf5` for the parallel version of `PACKAGE = hdf5`.

Alternatively, use `MODULEDIR` for a fully explicit path.
Note: the module directory is created afresh;  `MODULEDIRADD` to prevent it first being erased,
for instance if you want to install multiple packages in the same module directory
(see `netcdf` and `netcdff`).

### Lib,Inc,Bin and such

By default, the module will have variables for an include and lib directory.

- If there is no include dir, set `NOINC = 1`;
- If there is no lib dir, set `NOLIB = 1`;
- If there is a bin dir, set `HASBIN = 1`.

If the include directory is non-standard, specify `INCLUDELOC = share/include` or so.

Depending on inscrutable cmake mechanisms, the library dir can be `lib` or `lib64`. Mpm searches for either and sets the `LIB` variable accordingly.

The `INCLUDE`, `PATH`, `LD_LIBRARY_PATH` variables are updated accordingly.

The settings `PYTHONPATHABS`, `PYTHONPATHREL` update the `PYTHONPATH` 
variable with an absolute path, and a path relative to the installation respectively.

### Discoverability

If the package generates `.cmake` files, specify `PREFIXPATHSET = 1`.
If the package generates `.pc` files, specify 

- `PKGCONFIG = path` for a path relative to the installation, or
- `PKGCONFIGLIB = path` for a path relative to the lib directory, regardless whether that is `lib` or `lib64`.

### More

More settings:

- `ABOUT` is a compulsory one-line description of the package; this winds up in the help of the modulefile.
- `CATEGORY` gives a `whatis` line in the module; typical examples are `"library, geophysics"` or `"application, chemistry"`.
- `URL`, `SOFTWAREURL` are URLs for homepage and software page;
- `DEPENDSON = package` : inserts a `depends_on( "package" )` line;
- `DEPENDSONCURRENT = package` generates a `depends_on` clause that additionally includes the version number of the currently loaded package.

## List of Configuration Options

The following block of options needs to come first.

- `PACKAGE` : should be lowercase. This usually corresponds to the name of the dowloaded software, but not necessarily the installed software: you can set `MODULENAME` for that.
- `PACKAGEVERSION` : is used for the module version unless you set `MODULEVERSION`.
- `ABOUT` : purely informative, for the help section of the modulefile.
- `URL` : homepage of the package.
- `DOCURL` : separate link to documentation or installation instructions.
- `DOWNLOADURL` : the URL that is passed to `wget` for downloading. This will probably use the `PACKAGEVERSION` macro to make it portable.
- `MODE` : one of `core,seq,mpi,hybrid`. This mostly determines the location of the module file: for `core` it winds up outside compiler control; `seq` places it under compiler control; `mpi` places it under compiler and mpi control.
- `BUILDSYSTEM`: one of `autotools, cmake, make, petsc, pip`.

Next you need to specify options for the build.

- `MODULES` : space-separated list of modules that need to be loaded prior to configure/build. Note: the environment variable `SYSTEMMODULES` can be used for things like `automake, cmake`: if the system version is too old you can `SYSTEMMODULES=cmake mpm.py ...`.
- `CMAKEFLAGS, CONFIGUREFLAGS, ...FLAGS` : options for the configure stage of the build.