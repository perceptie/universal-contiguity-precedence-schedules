CXXFLAGS ?= -std=c++20 -O3 -march=native -fPIC -Wall -Wextra -Wpedantic
LIB := $(if $(filter Darwin,$(shell uname -s)),libusn_core.dylib,libusn_core.so)

$(LIB): usn_core.cpp $(wildcard *.inc)
	$(CXX) $(CXXFLAGS) -shared usn_core.cpp -o $@.tmp
	mv $@.tmp $@
