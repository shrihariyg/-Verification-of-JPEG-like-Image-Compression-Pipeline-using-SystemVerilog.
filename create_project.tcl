# create_project.tcl
# Automates the creation of a Vivado project for the JPEG pipeline

set project_name "jpeg_project"
set project_dir "./vivado_project"
set part_name "xc7a35tcpg236-1"

# Create project
create_project -force $project_name $project_dir -part $part_name

# Required RTL Files
# Packages must be compiled first
add_files -norecurse "rtl/jpeg_pkg.sv"
add_files -norecurse "rtl/jpeg_huffman_pkg.sv"

# Add the rest of RTL files
add_files -norecurse {
    rtl/block_aligner.sv
    rtl/dct_1d_real.sv
    rtl/dct_2d_real.sv
    rtl/huffman_encoder.sv
    rtl/quantizer.sv
    rtl/transpose_ram_real.sv
    rtl/zigzag_reorder.sv
    rtl/jpeg_dut_top.sv
}

# Add Testbench Files
add_files -fileset sim_1 -norecurse {
    tb/jpeg_tb.sv
    tb/jpeg_image_tb.sv
    tb/debug_tb.sv
}

# Add Data Files
add_files -fileset sim_1 [glob data/*]

# Set Top Modules
set_property top jpeg_dut_top [current_fileset]
set_property top jpeg_tb [get_filesets sim_1]

# Set include directories if needed
# set_property include_dirs {rtl/} [current_fileset]

puts "Vivado project created successfully. You can now launch simulation separately."
