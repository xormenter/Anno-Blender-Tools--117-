# Core round-trip corpus report

game `D:\Anno-Modding\Anno 117`, sample 30/type, seed 117, mode blender

| type | files | IDENTICAL | EQUIVALENT | DIFFERENT | ERROR | SKIPPED | total s | max s |
|---|---|---|---|---|---|---|---|---|
| cfg | 114 | 58 | 0 | 28 | 28 | 0 | 566.2 | 112.31 |
| ifo | 70 | 70 | 0 | 0 | 0 | 0 | 512.6 | 112.31 |
| forced | 58 | 50 | 0 | 0 | 0 | 8 | 0.0 | 0.00 |
| fc | 35 | 35 | 0 | 0 | 0 | 0 | 433.2 | 112.31 |

## cfg

codec counters (sum / files with >0): none

differences (path, files):

- `/Config/Center.y: text '0.21655296' != '0'`: 2
- `/Config/MeshCenter.y: text '0.21655296' != '0'`: 2
- `/Config/MeshExtent.y: text '0.21706338' != '4.9368415e-16'`: 2
- `/Config/Extent.y: text '0.21706338' != '4.9368415e-16'`: 2
- `/Config/MeshCenter.y: text '0.88612115' != '0.88671875'`: 2
- `/Config/MeshExtent.y: text '2.1754475' != '2.1757812'`: 2
- `/Config/Extent.z: text '4' != '3.1962004'`: 2
- `/Config/MeshRadius: text '5.041786' != '5.008492'`: 2
- `/Config/Extent.y: text '2.1754475' != '2.1757812'`: 2
- `/Config/Radius: text '6.06074' != '5.008492'`: 2
- `/Config/Center.z: text '0' != '0.01260674'`: 2
- `/Config/MeshCenter.z: text '0.06305671' != '0.01260674'`: 2
- `/Config/Center.y: text '0.88612115' != '0.88671875'`: 2
- `/Config/MeshExtent.z: text '3.247508' != '3.1962004'`: 2
- `/Config/Radius: text '11.58231' != '4.7398286'`: 1
- `/Config/MeshCenter.z: text '-9.858608e-05' != '0.004420437'`: 1
- `/Config/Center.z: text '-0.5210147' != '0.004420437'`: 1
- `/Config/Center.x: text '1.5131346' != '0.028405696'`: 1
- `/Config/Extent.y: text '8.671482' != '1.5632195'`: 1
- `/Config/MeshRadius: text '5.083253' != '4.656731'`: 1
- `/Config/MeshCenter.y: text '1.8625342' != '0.83760214'`: 1
- `/Config/Center.y: text '-4.2563534' != '0.5638886'`: 1
- `/Config/MeshCenter.x: text '0.028405666' != '0.028405696'`: 1
- `/Config/MeshExtent.y: text '2.3348181' != '1.2895061'`: 1
- `/Config/Extent.y: text '1.3701645' != '1.2522666'`: 1
- `/Config/Center.z: text '-0.27755523' != '-0.16496003'`: 1
- `/Config/MeshRadius: text '2.5049164' != '2.3273559'`: 1
- `/Config/Center.y: text '0.73763645' != '0.7954826'`: 1
- `/Config/MeshCenter.z: text '-0.13884604' != '-0.16496003'`: 1
- `/Config/MeshCenter.x: text '0.018533826' != '-0.0068510175'`: 1

non-identical files:

- DIFFERENT `data/base/graphics/skins/skin_05_white/roman/units/ships/flagship_01/flagship_01.cfg` /Config/MeshCenter.z: text '-9.858608e-05' != '0.004420437'; /Config/Center.x: text '1.5131346' != '0.028405696'; /Config/MeshExtent.y: text '2.3348181' != '1.2895061'
- DIFFERENT `data/shared/base/graphics/skins/skin_02_moss/celtic/buildings/residences/residence_tier03_02/residence_tier03_02_skin_02.cfg` /Config/MeshCenter.z: text '-0.13884604' != '-0.16496003'; /Config/Center.x: text '-0.13445365' != '-0.0068510175'; /Config/MeshExtent.y: text '1.2743273' != '1.2522666'
- ERROR `data/base/graphics/celtic/units/inhabitants/special/parade/residents/residents_confetti_01.cfg` ExportBlockedError: 2 issue(s) block the export: resident_tier03_lean_m_01_lod0.001_mesh: editing skinned meshes is not supported yet; the original rdm is kept
- DIFFERENT `data/dlc01/graphics/library/effects/smoke/smoke_volcano_rock_02.cfg` /Config/MeshCenter.z: text '0.08722451' != '0.084430374'; /Config/Center.x: text '-1.6855044' != '0.21652247'; /Config/MeshExtent.y: text '7.884195' != '7.8675494'
- DIFFERENT `data/cdlc03/graphics/roman/buildings/ornaments/water_statue_01/water_statue_01.cfg` /Config/MeshCenter.z: text '0.71742153' != '0.4498257'; /Config/Center.x: text '0.2336322' != '0.015028165'; /Config/Center.z: text '0.71742153' != '0.4498257'
- ERROR `data/base/graphics/library/modular_level_kits/manx_island/manx_depot_03_empty.cfg` ExportBlockedError: 1 issue(s) block the export: FeedbackBlocker intersects itself.
- DIFFERENT `data/base/graphics/library/props/fences/polygon_field_fence/fence_s004_v3.cfg` /Config/MeshCenter.z: text '0.095551506' != '-0.003407443'; /Config/MeshExtent.y: text '0.1450642' != '0.11889827'; /Config/Center.z: text '0.095551506' != '0.03202699'
- ERROR `data/base/graphics/library/wildlife/_old/wolf/dire_wolf.cfg` ExportBlockedError: 1 issue(s) block the export: wolf_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept
- DIFFERENT `data/base/graphics/roman/buildings/wonders/coliseum/coliseum_no_event.cfg` /Config/Center.x: text '-0.10320473' != '-0.06779766'; /Config/MeshRadius: text '20.830381' != '19.95994'; /Config/Extent.x: text '15.559425' != '14.594832'
- DIFFERENT `data/base/graphics/ui/infolayer3d/infolayer_a7_surrender_ship.cfg` /Config/Center.x: text '-0.2898074' != '-0.0019159615'; /Config/MeshRadius: text '1.009937' != '0.71358305'; /Config/Extent.x: text '0.61438966' != '0.49769226'
- DIFFERENT `data/cdlc03/graphics/roman/buildings/ornaments/mountain_statue_01/medusa_latium_01.cfg` /Config/Center.x: text '-5.0165796' != '-1.5770124'; /Config/MeshRadius: text '14.586653' != '9.8232355'; /Config/Extent.x: text '9.945853' != '6.51224'
- ERROR `data/dlc02/graphics/roman/buildings/wonders/hippodrome/crowd/hippodrome_crowd_group_5_variant_1.cfg` ExportBlockedError: 13 issue(s) block the export: resident_tier01_plus_m_01_lod0.002_mesh: editing skinned meshes is not supported yet; the original rdm is kept
- ERROR `shared/base/graphics/roman/buildings/production/mountain/limestone_blocks/props/animated_lorry_02.cfg` ExportBlockedError: 4 issue(s) block the export: lorry_02_animated_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept
- DIFFERENT `data/base/graphics/library/modular_level_kits/valeria_island/valeria_temple_main_01.cfg` /Config/Files/Config[57]/Transformer/Config/NonUniformScale.y: text '3.699999' ~ '3.6999989'; /Config/Files/Config[57]/Transformer/Config/Rotation.z: text '-0.502003' != '-0.50200635'; /Config/Files/Config[57]/Transformer/Config/Rotation.w: text '0.497133' != '0.49713627'
- DIFFERENT `data/base/graphics/celtic/buildings/production/fashion/trousers/fashion_trousers.cfg` /Config/MeshExtent.y: text '1.5261005' != '1.3487124'; /Config/Center.z: text '0.05439794' != '0.058673814'; /Config/Center.x: text '0.048526287' != '0.020833492'
- DIFFERENT `data/base/graphics/library/modular_level_kits/generic/generic_celtic_ruins/sacred_celtic_tree_01_phase02.cfg` /Config/MeshExtent.y: text '3.04013' != '0.40944776'; /Config/Center.z: text '-0.25462294' != '-0.19562516'; /Config/Center.x: text '-0.7417631' != '0.21266288'
- ERROR `data/base/graphics/roman/buildings/production/construction/concrete/construction_concrete.cfg` ExportBlockedError: 2 issue(s) block the export: worker_muscular_m_01_mesh: editing skinned meshes is not supported yet; the original rdm is kept
- DIFFERENT `data/base/graphics/roman/buildings/production/fashion/necklace/fashion_necklace.cfg` /Config/MeshExtent.y: text '1.8520739' ~ '1.8520738'; /Config/Center.x: text '0' != '-0.018639028'; /Config/Radius: text '3.9912627' != '3.1611'
- DIFFERENT `data/base/graphics/roman/buildings/production/ingredient/olive_oil/ingredient_olive_oil.cfg` /Config/MeshExtent.y: text '1.5902679' != '1.1291578'; /Config/Center.z: text '0.0020246506' != '0.05116999'; /Config/Center.x: text '-0.0051600933' != '-0.07045555'
- ERROR `data/base/graphics/roman/buildings/production/military/ropes/military_ropes.cfg` ExportBlockedError: 1 issue(s) block the export: military_rope_crank_mesh: editing skinned meshes is not supported yet; the original rdm is kept
- DIFFERENT `data/base/graphics/roman/quest/movie/legionaires/adjusted_walking_single_leginaire_120meters.cfg` /Config/Radius: text '21.417953' != '21.011967'; /Config/Extent.y: text '0.21706338' != '4.9368415e-16'; /Config/MeshExtent.y: text '0.21706338' != '4.9368415e-16'
- DIFFERENT `data/base/graphics/roman/quest/movie/legionaires/adjusted_walking_single_leginaire_30meters.cfg` /Config/Radius: text '5.8243585' != '5.734679'; /Config/Extent.y: text '0.21706338' != '4.9368415e-16'; /Config/MeshExtent.y: text '0.21706338' != '4.9368415e-16'
- DIFFERENT `data/cdlc01/graphics/skins/skin01_mosaics/roman/buildings/public/forum/forum_01_skin_01.cfg` /Config/Radius: text '11.675954' != '11.04529'; /Config/Extent.z: text '6.2' != '5.873842'; /Config/Extent.x: text '9.006983' != '8.410366'
- DIFFERENT `data/cdlc02/graphics/roman/buildings/ornaments/pond/pond_round.cfg` /Config/Radius: text '13.874167' != '1.2990006'; /Config/Extent.y: text '7.871166' != '0.4970351'; /Config/MeshExtent.y: text '0.7621124' != '0.37325925'
- DIFFERENT `data/cdlc03/graphics/roman/buildings/ornaments/music_hall_01/music_hall_01.cfg` /Config/Radius: text '5.902506' != '4.7465153'; /Config/Extent.y: text '1.9332379' ~ '1.9332378'; /Config/MeshExtent.y: text '1.9332379' ~ '1.9332378'
- DIFFERENT `data/dlc01/graphics/roman/buildings/production/mountain/mountain_iron_ore_vulcanos/mountain_iron_ore_vulcanos_workarea.cfg` /Config/Radius: text '10.304844' != '6.0302324'; /Config/Extent.y: text '4.311884' != '1.795279'; /Config/MeshExtent.y: text '4.311884' != '1.795279'
- DIFFERENT `data/dlc02/graphics/roman/buildings/wonders/hippodrome/hippodrome.cfg` /Config/Radius: text '34.351604' != '31.44283'; /Config/Extent.y: text '7.584668' != '3.119652'; /Config/MeshExtent.y: text '6.7255406' != '3.119652'
- DIFFERENT `data/dlc03/graphics/roman_egypt/buildings/institutuion/mini_institution_02/mini_institution_02.cfg` /Config/Radius: text '1.9945215' != '1.1501654'; /Config/Extent.y: text '0.9236428' != '0.8102067'; /Config/MeshExtent.y: text '0.8143319' != '0.8102067'
- DIFFERENT `data/dlc03/graphics/roman_egypt/buildings/military/barracks/barracks_01.cfg` /Config/Radius: text '6.541491' != '5.3021574'; /Config/Extent.y: text '1.5136397' != '1.3849335'; /Config/MeshExtent.y: text '1.5136397' != '1.3849335'
- DIFFERENT `data/dlc03/graphics/roman_egypt/buildings/production/heavy/silica/heavy_silica.cfg` /Config/Radius: text '7.9572086' != '4.6313496'; /Config/Extent.y: text '3.3159568' != '1.2604152'; /Config/MeshExtent.y: text '1.7357745' != '1.2604152'
- DIFFERENT `data/base/graphics/roman/buildings/harbor/shipyard/shipyard_heightmesh_01.cfg` /Config/Radius: text '8.143813' != '7.975448'; /Config/Extent.z: text '3.658657' ~ '3.6586568'; /Config/Extent.x: text '5.8284254' != '5.5907626'
- ERROR `data/base/graphics/celtic/buildings/production/field/dye/modules/dye_plant_field_04x04_v1.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/celtic/environment/props/vegetation/bushes/bush_07_b/bush_07_b.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/celtic/environment/third_party_feedback/residents/chicken_feeder_01.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/celtic/infrastructure/street_01/street_building_connector.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/library/modular_level_kits/caeso_island/sunsail_shape03.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/library/modular_level_kits/diana_island/diana_colonade_decorated_04.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/library/modular_level_kits/valeria_island/valeria_fountain_01.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/library/props/decoration/cloth/banderole_valeria_01.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 
- ERROR `data/base/graphics/library/props/ornamental/statues/roman_statue_emperor.cfg` worker crashed (exit 3221225477): : {blocking[0].message}") anno117_tools.core.errors.ExportBlockedError: 1 issue(s) block the export: spermwhale_lod0_mesh: editing skinned meshes is not supported yet; the original rdm is kept Error   : EXCEPTION_ACCESS_VIOLATION Address : 0x00007FF634FA6D6E Module  : blender.exe Thread  : 00004df8 

slowest: `data/dlc02/graphics/roman/buildings/wonders/hippodrome/hippodrome.cfg` 112.31s, `data/base/graphics/roman/buildings/wonders/coliseum/coliseum_no_event.cfg` 68.97s, `data/base/graphics/skins/skin_05_white/roman/units/ships/flagship_01/flagship_01.cfg` 27.51s, `data/base/graphics/roman/buildings/military/encampment_siege_engines/encampment_siege_engines_playercolor.cfg` 17.65s, `data/base/graphics/celtic/buildings/production/fashion/trousers/fashion_trousers.cfg` 17.47s

## ifo

codec counters (sum / files with >0): none

slowest: `data/dlc02/graphics/roman/buildings/wonders/hippodrome/hippodrome.ifo` 112.31s, `data/base/graphics/roman/buildings/wonders/coliseum/coliseum_no_event.ifo` 68.97s, `data/base/graphics/skins/skin_05_white/roman/units/ships/flagship_01/flagship_01.ifo` 27.51s, `data/base/graphics/roman/buildings/military/encampment_siege_engines/encampment_siege_engines_playercolor.ifo` 17.65s, `data/base/graphics/celtic/buildings/production/fashion/trousers/fashion_trousers.ifo` 17.47s

## forced

codec counters (sum / files with >0): none

skipped: 8 ()

slowest: `data/base/graphics/skins/skin_05_white/roman/units/ships/flagship_01/flagship_01.cfg` 0.00s, `data/shared/base/graphics/skins/skin_02_moss/celtic/buildings/residences/residence_tier03_02/residence_tier03_02_skin_02.cfg` 0.00s, `shared/base/graphics/roman/buildings/ornaments/twitchdrops/flagpole_01/flagpole_01.cfg` 0.00s, `data/base/graphics/library/effects/fire/fire_roof_damage_01.cfg` 0.00s, `data/base/graphics/roman_celtic/buildings/residences/residence_tier02_estate04/residence_tier02_estate04.cfg` 0.00s

## fc

codec counters (sum / files with >0): none

slowest: `data/dlc02/graphics/roman/buildings/wonders/hippodrome/hippodrome.fc` 112.31s, `data/base/graphics/roman/buildings/wonders/coliseum/coliseum_no_event.fc` 68.97s, `data/base/graphics/roman/buildings/military/encampment_siege_engines/encampment_siege_engines_playercolor.fc` 17.65s, `data/base/graphics/celtic/buildings/production/fashion/trousers/fashion_trousers.fc` 17.47s, `data/base/graphics/roman_celtic/buildings/residences/residence_tier02_estate04/residence_tier02_estate04.fc` 17.11s
