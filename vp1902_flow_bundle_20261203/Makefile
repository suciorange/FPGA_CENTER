#changed by Jeffrey on 3/31/2022, to accomodate 2021.12-2 update
#changed by Jeffrey on 12/26/2022 to make the flow looks clean and stright forward

#DATE := `date +"%m-%d-%Y"`


#all: clean analyze to_rtlc  to_condition to_vis to_recondb to_pbannotate to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr pack
all: clean analyze to_rtlc  to_condition to_vis to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr pack
#all: clean analyze to_rtlc  to_condition to_vis to_recondb to_pbannotate to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr to_wavegen pack
#all_cut: clean analyze to_rtlc  to_condition to_vis to_pbannotate to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr to_wavegen
#all: clean analyze to_rtlc  to_condition to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr
all_misc:to_condition to_vis to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr pack
wavegen: clean analyze to_rtlc  to_condition to_vis to_recondb to_pbannotate to_qualify to_part to_split to_tbuild to_route to_edit to_wrap  to_spnr to_wavegen pack
all_1902:clean compile
	
copy:
	#rm ../copy_run/*
	cp $(project_name)/*.tcl $(project_name)/*.phd $(project_name)/*.rdc $(project_name)/*.cfg $(project_name)/*.hex $(project_name)/*.xdc $(project_name)/*.v $(project_name)/mem.list . 
	#cp $(project_name)/*.tcl $(project_name)*.phd $(project_name)*.rdc $(project_name)*.cfg Makefile ../copy_run

clean:
	rm -rf redcomp.out redrt.out rtl_work velrunopts.ini veloce.map  veloce.log  veloce.med _red_veloce.config _red_veloce.log _red_veloce.med visualizer.log redrdc.outputs redrdc.reports work VeloceGUI_recon_server.log vivado.jou

######################analyze : syntax check of the RTL input###########################
#redanalyze -work work -sv -mfcu -f +define+VPS+FLOW +define+mgc_n25g512a -f ${SPINOR_RELS}/hdl/n25g512a_vps_hdl.f
#ln -sf ${SPINOR_RELS}/examples/vsrc_ver/sfdp_n25q512a.hex SFDP_CFI_ARRAY.hex
compile:
	redlib work
	redmap work work
	redanalyze -work work -sv -mfcu -f ../filelist/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f
	redcomp





analyze:
	redlib work
	redmap work work
	redanalyze -work work -sv -mfcu -f ../filelist/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f

#####################################redcomp flow #####################################################
#rtlc --> condition --> qualify --> part --> split --> tbuild --> route --> edit --> wrap --> spnr --> wavegencompile (In reconstruction flow)

to_rtlc:
	redcomp -task rtlc
	#redcomp -task rtlc -settings redcomp.tcl
	#redcomp.tcl is now the default file

to_condition:
	redcomp -task condition -settings redcomp.tcl
	#redcomp -task condition.parse -settings redcomp.tcl

to_vis:
	redcomp -task visualizer

to_recondb:
	redcomp -task recondb -settings redcomp.tcl

#after this step, an scrit called launch_viasulizer.sh will be generated.

to_pbannotate:
	redcomp -task pbannotate -settings redcomp.tcl	

to_qualify:
	redcomp -task qualify -settings redcomp.tcl

to_part:
	redcomp -task part -settings redcomp.tcl

spart:
	redcomp -start_task part

to_split:
	redcomp -task split -settings redcomp.tcl
ssplit:
	redcomp -start_task split

to_tbuild:
	redcomp -task tbuild -settings redcomp.tcl

to_route:
	redcomp -task route -settings redcomp.tcl

to_edit:
	redcomp -task edit -settings redcomp.tcl

to_wrap:
	redcomp -task wrap -settings redcomp.tcl

to_spnr:
	redcomp -task spnr -settings redcomp.tcl

#for probeless
to_wavegen:
	redcomp -task wavegencompile -settings redcomp.tcl

#########################################################################################################


run:
	redrun -do "redrun.tcl"


#########################rdc flow#################################################

gen_rdc:
	redcomp -task rdc -settings redcomp.tcl

show_rdc:
	redrdc redcomp.out/rdc/outputs/rdc_hw.tcl
	#redrdc redcomp.out/rdc/outputs/rdc_rtlc.tcl
	#redrdc redcomp.out/rdc/outputs/rdc_condition.tcl
	#redrdc redcomp.out/rdc/outputs/rdc_qualify.tcl

###################################################################################



rtl2netlist:
	make gen_rdc
	redrtldb redcomp.out/rdc/outputs/rdc_condition.tcl	

	#usage get_cells -rtl {\i1.i2.sig[0]}

pack:
	redcomp -package outputs
##################visualizer implementation view
view:
	#vis -red
	redcomp -task view.post_rtlc
	#redcomp -task view.post_parse
	#redcomp -task view.annotate
	#redcomp -task view.post_condition
	#redcomp -task view.post_qualify
	#redcomp -task view.post_split
#################################################



#################this is for redverify flow############################## 
#For post Split and post Wrap emulation, make sure to refer to the correct test bench in redcomp.tcl
verify_in_emu: 
	redverify -target emulate -task rtlc -settings redcomp.tcl

verify_in_sim:
	redverify -target simulate -task rtlc -config red.config_bak -out_dir rtlc_sim -task_dir redcomp.out

###############################################################################################



########################convert the red.config to redcomp.tcl#################################
convert_config:
	redcomp -generate_tcl_settings
	#convert config to tcl
##############################################################################################
