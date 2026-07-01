# ============================================
# JPEG Compression - Vivado 2020 Simulation
# ============================================
# Usage:
#   vivado -mode batch -source run_simulation.tcl
# Or open in GUI:
#   vivado -source run_simulation.tcl
# ============================================

puts "Starting JPEG Simulation Setup..."

# Clean previous files
file delete -force sim_jpeg
file delete -force .Xil

# Create project
create_project -force sim_jpeg ./sim_jpeg -part xc7a35tcpg236-1

# Add RTL sources with -norecurse flag
add_files -fileset sources_1 [glob rtl/*.sv]

# Add testbench
add_files -fileset sim_1 [glob tb/*.sv]
add_files -fileset sim_1 [glob data/*]
set_property top jpeg_tb [get_filesets sim_1]

# Compile order
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

# Open Elaborate Design removed

# Run behavioral simulation (force full recompile)
launch_simulation -mode behavioral -step compile
launch_simulation -mode behavioral -step elaborate
launch_simulation -mode behavioral -step simulate

# Run to completion
run -all

puts "Simulation complete!"

