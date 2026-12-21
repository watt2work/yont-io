"""Anonymous hydro stream channels and per-case feature contracts."""

CATALOG_VERSION = 'hydro-stream-channels-v1'
C16_CATALOG_VERSION = 'hydro-stream-channels-v2'
CRITICAL_SOE_MASK_SIGNAL = 'hm_soe_critical_mask'
C16_LEGACY_CHANNELS = (
    'hm_soe_trip_present', 'hm_soe_first_offset', 'hm_soe_second_offset', 'hm_soe_clock_uncertainty', 'hm_soe_coverage',
)
COMMON = ('active_power', 'net_head', 'guide_vane_position')
EXISTING = {
    'headwater_level': ('LT-101', 'm', 'Memba seviyesi', 'Headwater level'),
    'turbine_flow': ('FT-201', 'm³/s', 'Türbin debisi', 'Turbine flow'),
    'penstock_pressure': ('PT-201', 'bar', 'Cebri boru basıncı', 'Penstock pressure'),
    'net_head': ('DH-201', 'm', 'Net düşü', 'Net head'),
    'guide_vane_position': ('ZT-301', '%', 'Ayar kanadı açıklığı', 'Guide vane opening'),
    'active_power': ('WT-401', 'MW', 'Aktif güç', 'Active power'),
    'bearing_temperature': ('TT-401', '°C', 'Jeneratör yatak sıcaklığı', 'Generator bearing temperature'),
    'tailwater_level': ('LT-501', 'm', 'Mansap seviyesi', 'Tailwater level'),
    'spillway_flow': ('FT-502', 'm³/s', 'Dolusavak debisi', 'Spillway flow'),
}
EXTRA = {
    'hm_pad_a_temperature': ('HM-TT-101', '°C', 'Yatak pad A sıcaklığı', 'Bearing pad A temperature'),
    'hm_pad_b_temperature': ('HM-TT-102', '°C', 'Yatak pad B sıcaklığı', 'Bearing pad B temperature'),
    'hm_pad_c_temperature': ('HM-TT-103', '°C', 'Yatak pad C sıcaklığı', 'Bearing pad C temperature'),
    'hm_bearing_coolant_flow': ('HM-FT-101', 'L/s', 'Yatak soğutma debisi', 'Bearing coolant flow'),
    'hm_backwash_active': ('HM-XS-201', '0/1', 'Süzgeç geri yıkama durumu', 'Strainer backwash state'),
    'hm_cooling_pump_active': ('HM-XS-202', '0/1', 'Ortak soğutma pompası', 'Common cooling pump state'),
    'hm_cooling_header_flow': ('HM-FT-201', 'L/s', 'Ortak soğutma hattı debisi', 'Common cooling header flow'),
    'hm_cooler_hot_air_temperature': ('HM-TT-301', '°C', 'Soğutucu sıcak hava girişi', 'Cooler hot-air inlet'),
    'hm_cooler_cold_air_temperature': ('HM-TT-302', '°C', 'Soğutucu soğuk hava çıkışı', 'Cooler cold-air outlet'),
    'hm_cooler_outlet_water_temperature': ('HM-TT-303', '°C', 'Soğutucu su çıkış sıcaklığı', 'Cooler outlet-water temperature'),
    'hm_cooler_water_flow': ('HM-FT-301', 'L/s', 'Generatör soğutucu su debisi', 'Generator cooler water flow'),
    'hm_reactive_power': ('HM-WT-301', 'MVAr', 'Reaktif güç', 'Reactive power'),
    'hm_stator_rtd_a': ('HM-TT-401', '°C', 'Stator RTD A', 'Stator RTD A'),
    'hm_stator_rtd_b': ('HM-TT-402', '°C', 'Stator RTD B', 'Stator RTD B'),
    'hm_stator_rtd_c': ('HM-TT-403', '°C', 'Stator RTD C', 'Stator RTD C'),
    'hm_stator_rtd_d': ('HM-TT-404', '°C', 'Stator RTD D', 'Stator RTD D'),
    'hm_excitation_current': ('HM-IT-501', 'A', 'Uyartım akımı', 'Excitation current'),
    'hm_excitation_voltage': ('HM-VT-501', 'V', 'Uyartım gerilimi', 'Excitation voltage'),
    'hm_terminal_voltage': ('HM-VT-502', 'kV', 'Stator uç gerilimi', 'Stator terminal voltage'),
    'hm_governor_accumulator_pressure': ('HM-PT-601', 'bar', 'Regülatör akümülatör basıncı', 'Governor accumulator pressure'),
    'hm_governor_pump_active': ('HM-XS-601', '0/1', 'Regülatör yağ pompası durumu', 'Governor oil-pump state'),
    'hm_governor_oil_temperature': ('HM-TT-701', '°C', 'Regülatör karter yağ sıcaklığı', 'Governor sump oil temperature'),
    'hm_governor_coolant_flow': ('HM-FT-701', 'L/s', 'Regülatör soğutma suyu debisi', 'Governor coolant flow'),
    'hm_governor_cooling_active': ('HM-XS-701', '0/1', 'Regülatör soğutma durumu', 'Governor cooling state'),
    'hm_inlet_valve_position': ('HM-ZT-801', '%', 'Giriş vanası konumu', 'Inlet valve position'),
    'hm_inlet_valve_open_time': ('HM-TE-801', 's', 'Giriş vanası son tam açma süresi', 'Inlet valve last full opening time'),
    'hm_inlet_valve_close_time': ('HM-TE-802', 's', 'Giriş vanası son tam kapama süresi', 'Inlet valve last full closing time'),
    'hm_inlet_valve_completed': ('HM-XS-801', '0/1', 'Giriş vana çevrimi tamamlama', 'Inlet valve completed-cycle feedback'),
    'hm_sequence_step_elapsed': ('HM-TE-901', 's', 'Geçiş adımı tamamlanma süresi', 'Completed transition-step duration'),
    'hm_sequence_elapsed': ('HM-TE-902', 's', 'İşletme geçişi toplam süresi', 'Complete operating-transition duration'),
    'hm_sequence_completed': ('HM-XS-901', '0/1', 'İşletme geçişi tamamlama', 'Operating transition complete'),
    'hm_sequence_direction': ('HM-XS-902', 'code', 'Başlatma veya durdurma yönü', 'Start or stop sequence direction'),
    'hm_rack_head_difference': ('HM-DH-1010', 'm', 'Izgara diferansiyel seviye farkı', 'Intake rack differential head'),
    'hm_shaft_displacement_x': ('HM-DT-131', 'µm RMS', 'Yatak X yer değiştirmesi', 'Bearing X displacement'),
    'hm_shaft_displacement_y': ('HM-DT-132', 'µm RMS', 'Yatak Y yer değiştirmesi', 'Bearing Y displacement'),
    'hm_shaft_speed': ('HM-ST-131', 'rpm', 'Mil devri', 'Shaft speed'),
    'hm_drain_pit_level': ('HM-LT-141', 'mm', 'Drenaj kuyusu seviyesi', 'Drainage pit level'),
    'hm_drain_pump_active': ('HM-XS-141', '0/1', 'Drenaj pompası durumu', 'Drainage pump state'),
    'hm_seal_water_supply_flow': ('HM-FT-151', 'L/s', 'Salmastra suyu besleme debisi', 'Seal water supply flow'),
    'hm_seal_prefilter_drain_active': ('HM-XS-151', '0/1', 'Salmastra ön filtre drenaj durumu', 'Seal prefilter drain state'),
    'hm_soe_trip_present': ('HM-SOE-160', '0/1', 'Trip olay kaydı var', 'Trip event available'),
    'hm_soe_first_offset': ('HM-SOE-161', 'ms', 'İlk aday zaman farkı', 'First candidate time relative to trip'),
    'hm_soe_second_offset': ('HM-SOE-162', 'ms', 'İkinci aday zaman farkı', 'Second candidate time relative to trip'),
    'hm_soe_clock_uncertainty': ('HM-SOE-163', 'ms', 'Olay saati belirsizliği', 'Event clock uncertainty'),
    'hm_soe_coverage': ('HM-SOE-164', 'ratio', 'Olay zinciri veri kapsamı', 'Sequence evidence coverage'),
    CRITICAL_SOE_MASK_SIGNAL: ('HM-SOE-165', 'bitmask', 'Kritik SOE teslim maskesi', 'Critical SOE delivery mask'),
    'hm_quality_test_channel': ('HM-QC-171', 'kPa', 'Kalite test serisi', 'Quality test channel'),
    'hm_quality_expected_channel': ('HM-QC-172', 'kPa', 'Kalite test referansı', 'Quality test reference channel'),
    'hm_quality_unit_match': ('HM-QC-173', '0/1', 'Kalite şeması birim eşleşmesi', 'Quality schema unit match'),
    'hm_quality_mapping_match': ('HM-QC-174', '0/1', 'Kalite şeması kanal eşleşmesi', 'Quality schema channel match'),
    'hm_quality_activity_expected': ('HM-QC-175', '0/1', 'Kalite testinde değişim beklentisi', 'Expected quality test channel activity'),
}

SIGNALS = {
    'C01': ('bearing_temperature', 'hm_pad_a_temperature', 'hm_pad_b_temperature',
            'hm_pad_c_temperature', 'hm_bearing_coolant_flow'),
    'C02': ('bearing_temperature', 'hm_backwash_active', 'hm_cooling_pump_active', 'hm_cooling_header_flow'),
    'C03': ('hm_cooler_hot_air_temperature', 'hm_cooler_cold_air_temperature', 'hm_cooler_outlet_water_temperature',
            'hm_cooler_water_flow', 'hm_reactive_power'),
    'C04': ('hm_stator_rtd_a', 'hm_stator_rtd_b', 'hm_stator_rtd_c', 'hm_stator_rtd_d',
            'hm_cooler_cold_air_temperature'),
    'C05': ('hm_excitation_current', 'hm_excitation_voltage', 'hm_reactive_power', 'hm_terminal_voltage'),
    'C06': ('hm_governor_accumulator_pressure', 'hm_governor_pump_active', 'hm_governor_oil_temperature'),
    'C07': ('hm_governor_oil_temperature', 'hm_governor_coolant_flow', 'hm_governor_cooling_active'),
    'C08': ('hm_inlet_valve_position', 'hm_inlet_valve_open_time', 'hm_inlet_valve_close_time',
            'hm_inlet_valve_completed'),
    'C09': ('hm_sequence_step_elapsed', 'hm_sequence_elapsed', 'hm_sequence_completed', 'hm_sequence_direction'),
    'C10': ('turbine_flow', 'headwater_level', 'hm_rack_head_difference'),
    'C11': ('turbine_flow', 'headwater_level', 'tailwater_level', 'penstock_pressure'),
    'C12': ('turbine_flow', 'tailwater_level', 'spillway_flow'),
    'C13': ('hm_shaft_displacement_x', 'hm_shaft_displacement_y', 'hm_shaft_speed'),
    'C14': ('hm_drain_pit_level', 'hm_drain_pump_active'),
    'C15': ('hm_seal_water_supply_flow', 'hm_seal_prefilter_drain_active'),
    'C16': (*C16_LEGACY_CHANNELS, CRITICAL_SOE_MASK_SIGNAL),
    'C17': ('hm_quality_test_channel', 'hm_quality_expected_channel', 'hm_quality_unit_match',
            'hm_quality_mapping_match', 'hm_quality_activity_expected'),
}

FEATURES = {
    'C01': (('pad_temperature_spread', '°C'), ('pad_group_temperature_delta', '°C'), ('bearing_coolant_flow', 'L/s')),
    'C02': (('strainer_backwash_duty', 'ratio'), ('cooling_header_flow', 'L/s'), ('bearing_temperature', '°C')),
    'C03': (('cooler_air_temperature_delta', '°C'), ('cooler_water_outlet_temperature', '°C'),
            ('cooler_water_flow', 'L/s'), ('reactive_power', 'MVAr')),
    'C04': (('rtd_local_excess', '°C'), ('rtd_adjacent_pair_excess', '°C'), ('stator_air_temperature_delta', '°C')),
    'C05': (('field_current_per_apparent_mva', 'A/MVA'), ('field_voltage', 'V'), ('terminal_voltage', 'kV')),
    'C06': (('governor_pressure_mean', 'bar'), ('governor_pump_duty', 'ratio'), ('governor_off_pressure_drop', 'bar')),
    'C07': (('governor_oil_temperature', '°C'), ('governor_coolant_flow', 'L/s'), ('oil_window_temperature_change', '°C')),
    'C08': (('inlet_valve_open_time', 's'), ('inlet_valve_close_time', 's'), ('valve_endpoint_deviation', '%')),
    'C09': (('sequence_step_time', 's'), ('sequence_total_time', 's'), ('step_fraction', 'ratio')),
    'C10': (('rack_loss_coefficient', 's²/m⁵'), ('rack_loss_window_change', 'm'), ('headwater', 'm')),
    'C11': (('hydraulic_efficiency', 'ratio'), ('power_minus_reference', 'MW'), ('measured_head_residual', 'm')),
    'C12': (('rough_envelope_intrusion', 'ratio'), ('rough_envelope_dwell', 'ratio'), ('tailwater_shortfall', 'm')),
    'C13': (('x_displacement', 'µm RMS'), ('y_displacement', 'µm RMS'), ('xy_displacement_difference', 'µm RMS')),
    'C14': (('drain_pump_duty', 'ratio'), ('pit_fill_increment', 'mm'), ('pit_level', 'mm')),
    'C15': (('seal_water_mean', 'L/s'), ('seal_water_minimum', 'L/s'), ('prefilter_drain_duty', 'ratio')),
}


def case_channels(case_id):
    local = SIGNALS[case_id]
    return (*COMMON, *local) if case_id in FEATURES else local


def channel_inventory():
    result = []
    for source, channels in (('existing-hydro', EXISTING), ('synthetic-hydro-extension', EXTRA)):
        for tag, (sensor_id, unit, tr, en) in channels.items():
            cases = [case_id for case_id in SIGNALS if tag in case_channels(case_id)]
            version = C16_CATALOG_VERSION if tag == CRITICAL_SOE_MASK_SIGNAL else CATALOG_VERSION
            result.append({'tag': tag, 'signal': tag, 'sensor_id': sensor_id, 'unit': unit, 'source': source,
                           'tr': tr, 'en': en, 'version': version, 'cases': cases})
    return result
