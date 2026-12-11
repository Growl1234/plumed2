find_path(ITENSOR_INCLUDE_DIR itensor/all.h)
find_library(ITENSOR_LIBRARY itensor)

include(FindPackageHandleStandardArgs)
find_package_handle_standard_args(ITensor REQUIRED_VARS ITENSOR_LIBRARY
                                                        ITENSOR_INCLUDE_DIR)
if(ITensor_FOUND AND NOT TARGET ITensor::itensor)
  add_library(ITensor::itensor UNKNOWN IMPORTED)
  set_target_properties(
    ITensor::itensor
    PROPERTIES IMPORTED_LOCATION "${ITENSOR_LIBRARY}"
               INTERFACE_INCLUDE_DIRECTORIES "${ITENSOR_INCLUDE_DIR}")
endif()
