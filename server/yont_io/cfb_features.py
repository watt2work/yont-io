"""CFB signal dictionary, engineering window features and read-only archive checks."""

from statistics import fmean, median

from .cfb_synthetic import CASES, RATED_POWER, cooling_state, pump_enthalpy_rise, pump_hydraulic_kw

SOURCE = 'synthetic-cfb'
CATALOG_VERSION = 'cfb-channels-v2'
CONTINUITY = 'cfb_episode_continuous'
CLIP_FRACTION = 0.995
CLIP_MIN_SAMPLES = 2

# A stable anonymous instrument order defines the synthetic dictionary IDs.
SIGNALS = {
    'cfb_active_power': ('MW', 'Aktif güç', 'Active power'),
    'cfb_unit_running': ('0/1', 'Ünite çalışma durumu', 'Unit running state'),
    'cfb_ambient_temperature': ('°C', 'Ortam sıcaklığı', 'Ambient temperature'),
    'cfb_crosswind_speed': ('m/s', 'Yan rüzgâr hızı', 'Crosswind speed'),
    'cfb_cooling_louver_open': ('ratio', 'Soğutma panjuru açıklığı', 'Cooling louver opening'),
    'cfb_deluge_active': ('0/1', 'Islatma devrede', 'Deluge operating state'),
    'cfb_cooling_water_flow': ('kg/s', 'Dolaşım suyu kütlesel debisi', 'Circulating water mass flow'),
    'cfb_cooling_supply_temp': ('°C', 'Kondenser besleme suyu sıcaklığı', 'Condenser cooling supply temperature'),
    'cfb_cooling_return_temp': ('°C', 'Kondenser dönüş suyu sıcaklığı', 'Condenser cooling return temperature'),
    'cfb_cond_pressure_abs': ('kPa(a)', 'Kondenser mutlak basıncı', 'Absolute condenser pressure'),
    'cfb_active_dry_surface': ('ratio', 'Etkin kuru soğutma yüzeyi', 'Active dry-cooling surface'),
    'cfb_feed_pump_flow': ('kg/s', 'Besi pompası ölçülen debisi', 'Measured feed pump mass flow'),
    'cfb_feed_meter_range': ('kg/s', 'Besi debimetresi üst aralığı', 'Feed flowmeter upper range'),
    'cfb_boiler_feed_flow': ('kg/s', 'Kazana besi suyu debisi', 'Boiler feedwater mass flow'),
    'cfb_spray_water_flow': ('kg/s', 'Püskürtme suyu debisi', 'Spray water mass flow'),
    'cfb_feed_suction_pressure': ('kPa(a)', 'Besi pompası emiş basıncı', 'Feed pump suction pressure'),
    'cfb_feed_discharge_pressure': ('kPa(a)', 'Besi pompası basma basıncı', 'Feed pump discharge pressure'),
    'cfb_feed_suction_temp': ('°C', 'Besi pompası emiş sıcaklığı', 'Feed pump suction temperature'),
    'cfb_feed_discharge_temp': ('°C', 'Besi pompası basma sıcaklığı', 'Feed pump discharge temperature'),
    'cfb_feed_motor_power': ('kW', 'Besi motoru elektrik gücü', 'Feed pump motor electrical input'),
    'cfb_feed_motor_efficiency': ('ratio', 'Besi motoru verim referansı', 'Feed pump motor efficiency reference'),
    'cfb_fgd_slurry_density': ('kg/m³', 'Absorber çamur yoğunluğu', 'Absorber slurry density'),
    'cfb_fgd_absorber_level': ('m', 'Absorber seviyesi', 'Absorber level'),
    'cfb_fgd_motor_rating': ('A', 'FGD motor nominal akımı', 'FGD motor rated current'),
    'cfb_fgd_motor_current': ('A', 'FGD motor akımı', 'FGD motor current'),
    'cfb_fgd_winding_temp': ('°C', 'FGD motor sargı sıcaklığı', 'FGD motor winding temperature'),
    'cfb_fgd_vibration_de': ('mm/s RMS', 'FGD tahrik ucu titreşimi', 'FGD drive-end vibration'),
    'cfb_fgd_vibration_nde': ('mm/s RMS', 'FGD karşı uç titreşimi', 'FGD non-drive-end vibration'),
    'cfb_archive_alert_changes': ('count', 'Arşiv alarm durum değişimi sayacı', 'Archived alarm transition counter'),
    'cfb_circ_pump_trip_record': ('0/1', 'Dolaşım pompası açma kaydı', 'Circulation pump trip record'),
    'cfb_circ_temp_a_quality': ('0/1', 'Yatak A sıcaklık vericisi kalitesi', 'Bearing A temperature transmitter quality'),
    'cfb_circ_temp_a': ('°C', 'Yatak sıcaklığı A', 'Bearing temperature A'),
    'cfb_circ_temp_b': ('°C', 'Yatak sıcaklığı B', 'Bearing temperature B'),
    'cfb_circ_temp_c': ('°C', 'Yatak sıcaklığı C', 'Bearing temperature C'),
    'cfb_archive_expected_binding': ('code', 'Beklenen arşiv kanal eşlemesi', 'Expected archive channel binding'),
    'cfb_archive_observed_binding': ('code', 'Gözlenen arşiv kanal eşlemesi', 'Observed archive channel binding'),
    'cfb_archive_review_available': ('0/1', 'Arşiv inceleme verisi mevcut', 'Archive review data available'),
    'cfb_replay_variable': ('ratio', 'Tekrar oynatılan referans girdi', 'Replayed reference input'),
    'cfb_replay_archive_alert': ('0/1', 'Tekrar oynatmada arşiv alarmı', 'Archived alert in replay'),
    'cfb_rotor_speed': ('rpm', 'Mil devri', 'Rotor speed'),
    'cfb_historian_trip_alert': ('0/1', 'Arşiv açma bildirimi', 'Historian trip notification'),
    'cfb_planned_stop': ('0/1', 'Planlı duruş kaydı', 'Planned stop record'),
    'cfb_fan_bearing_vibration': ('mm/s RMS', 'Fan yatak titreşimi', 'Fan bearing vibration'),
    'cfb_fan_archived_alert': ('0/1', 'Fan arşiv bildirimi', 'Fan archive notification'),
    'cfb_fan_sample_age': ('s', 'Fan ölçümü örnek yaşı', 'Fan sample age'),
    'cfb_qc_pressure_a': ('kPa(a)', 'Kalite inceleme basıncı A', 'Quality review pressure A'),
    'cfb_qc_pressure_b': ('kPa(a)', 'Kalite inceleme basıncı B', 'Quality review pressure B'),
    'cfb_qc_pressure_c': ('kPa(a)', 'Kalite inceleme basıncı C', 'Quality review pressure C'),
    'cfb_qc_unit_match': ('0/1', 'Arşiv birim eşlemesi', 'Archive unit match'),
    'cfb_qc_scale_match': ('0/1', 'Arşiv ölçek eşlemesi', 'Archive scale match'),
    CONTINUITY: ('0/1', 'Sentetik bölüm sürekliliği', 'Synthetic episode continuity'),
    'cfb_steam_load': ('kg/s', 'Türbine giren buhar debisi', 'Steam mass flow entering the turbine'),
    'cfb_dry_cooling_bank': ('code', 'İncelenen kuru soğutma bölümü', 'Dry-cooling bank under review'),
    'cfb_dry_cooling_work_order': ('code', 'Sentetik bakım kaydı numarası', 'Synthetic work-order reference'),
    'cfb_dry_cooling_work_state': ('code', 'Kuru soğutma bakım durumu', 'Dry-cooling maintenance state'),
    'cfb_feed_suction_flow': ('kg/s', 'Besi pompası emiş debisi', 'Feed pump suction mass flow'),
    'cfb_feed_return_flow': ('kg/s', 'Asgari debi dönüş kolu debisi', 'Minimum-flow return branch mass flow'),
    'cfb_feed_return_valve_position': ('ratio', 'Dönüş vanası konum geri bildirimi', 'Return valve position feedback'),
    'cfb_feed_pump_running': ('0/1', 'Besi pompası çalışma durumu', 'Feed pump run feedback'),
    'cfb_feed_flow_quality': ('code', 'Besi debimetresi kalite kodu', 'Feed flowmeter sample quality'),
    'cfb_feed_pump_speed': ('rpm', 'Besi pompası mil devri', 'Feed pump shaft speed'),
    'cfb_feed_flow_raw_current': ('mA', 'Besi debi vericisi ham akım çıkışı', 'Feed flow transmitter raw current'),
    'cfb_feed_flow_range_state': ('code', 'Besi debimetresi aralık durumu', 'Feed flowmeter range state'),
    'cfb_fgd_pump_running': ('0/1', 'FGD sirkülasyon pompası çalışıyor', 'FGD recirculation pump running'),
    'cfb_fgd_bearing_temp_de': ('°C', 'FGD tahrik ucu yatak sıcaklığı', 'FGD drive-end bearing temperature'),
    'cfb_fgd_bearing_temp_nde': ('°C', 'FGD karşı uç yatak sıcaklığı', 'FGD non-drive-end bearing temperature'),
    'cfb_fgd_slurry_flow_estimate': ('m³/s', 'FGD tahmini çamur debisi', 'FGD estimated slurry volume flow'),
    'cfb_fgd_alert_active': ('0/1', 'FGD arşiv alarmı açık', 'FGD archive alert open state'),
    'cfb_fgd_alert_opened_at': ('s since epoch', 'Son FGD alarmı açılma zamanı', 'Latest FGD alert opening time'),
    'cfb_fgd_alert_closed_at': ('s since epoch', 'Son FGD alarmı kapanma zamanı', 'Latest FGD alert closing time'),
    'cfb_fgd_vibration_de_quality': ('code', 'FGD tahrik ucu titreşim kalitesi', 'FGD drive-end vibration quality'),
    'cfb_fgd_vibration_nde_quality': ('code', 'FGD karşı uç titreşim kalitesi', 'FGD non-drive-end vibration quality'),
    'cfb_fgd_archive_binding': ('code', 'FGD analiz girdi konumu', 'FGD archive analysis input position'),
    'cfb_circ_pump_running': ('0/1', 'Seçili soğutma suyu pompası çalışıyor', 'Selected cooling-water pump running'),
    'cfb_circ_pump_shutdown_at': ('s since epoch', 'Soğutma suyu pompası duruş zamanı', 'Cooling-water pump stop time'),
    'cfb_archive_asset_family': ('code', 'Arşiv girdisinin ekipman ailesi', 'Archive input asset family'),
    'cfb_archive_measurement_point': ('code', 'Arşiv girdisinin ölçüm noktası', 'Archive input measurement point'),
    'cfb_archive_shared_sensor_approved': ('0/1', 'Kanonik ortak ölçüm onay kaydı', 'Canonical shared measurement approval'),
    'cfb_archive_config_revision': ('code', 'Arşiv girdi yapılandırması sürümü', 'Archive input configuration revision'),
    'cfb_thrust_metal_temp': ('°C', 'Eksenel itme yatağı metal sıcaklığı', 'Thrust bearing metal temperature'),
    'cfb_generator_bearing_temp': ('°C', 'Jeneratör yatak sıcaklığı', 'Generator bearing temperature'),
    'cfb_generator_bearing_vibration': ('mm/s RMS', 'Jeneratör yatak titreşimi', 'Generator bearing vibration'),
    'cfb_replay_archive_release': ('code', 'Tekrar oynatılan arşiv ifadesi sürümü', 'Replayed archive expression release'),
    'cfb_operations_stop_kind': ('code', 'Bağımsız işletme duruş kaydı türü', 'Independent operations stop record type'),
    'cfb_operations_stop_at': ('s since epoch', 'Bağımsız işletme duruş kayıt zamanı', 'Independent operations stop record time'),
    'cfb_trip_status': ('0/1', 'Açma durum geri bildirimi', 'Trip status feedback'),
    'cfb_trip_archive_coverage': ('0/1', 'Açma arşivi kapsama durumu', 'Trip archive coverage state'),
    'cfb_fan_running': ('0/1', 'İzlenen fan çalışma durumu', 'Monitored fan run feedback'),
    'cfb_fan_vibration_quality': ('code', 'Fan titreşim kalitesi', 'Fan vibration quality'),
    'cfb_boiler_steam_flow': ('kg/s', 'Kazan buhar çıkış debisi', 'Boiler steam outlet mass flow'),
    'cfb_boiler_steam_archive_alert': ('0/1', 'Kazan buhar dengesi arşiv bildirimi', 'Boiler steam balance archive notification'),
    'cfb_qc_operating_state': ('code', 'Kalite inceleme işletim durum kodu', 'Quality review equipment state code'),
    'cfb_qc_sample_timestamp': ('s since epoch', 'Basınç A kaynak örnek zamanı', 'Pressure A source sample time'),
    'cfb_qc_pressure_a_quality': ('code', 'Basınç A kaynak kalite kodu', 'Pressure A source quality status'),
    'cfb_boiler_steam_balance_residual': ('kg/s', 'Kazan besi suyu ve buhar dengesi farkı', 'Boiler feedwater and steam balance residual'),
}

_OPERATION = ('cfb_active_power', 'cfb_unit_running')
_COOLING = (*_OPERATION, 'cfb_ambient_temperature', 'cfb_crosswind_speed', 'cfb_cooling_louver_open',
            'cfb_deluge_active', 'cfb_cooling_water_flow', 'cfb_cooling_supply_temp', 'cfb_cooling_return_temp',
            'cfb_cond_pressure_abs', 'cfb_active_dry_surface')
_FEED = (*_OPERATION, 'cfb_ambient_temperature', 'cfb_feed_pump_flow', 'cfb_feed_meter_range', 'cfb_feed_motor_power')
CHANNELS = {
    'TC-01': _COOLING, 'TC-02': _COOLING,
    'TC-03': (*_FEED, 'cfb_boiler_feed_flow', 'cfb_spray_water_flow'),
    'TC-04': (*_FEED, 'cfb_feed_suction_pressure', 'cfb_feed_discharge_pressure', 'cfb_feed_suction_temp',
              'cfb_feed_discharge_temp', 'cfb_feed_motor_efficiency'),
    'TC-05': (*_OPERATION, 'cfb_ambient_temperature', 'cfb_fgd_slurry_density', 'cfb_fgd_absorber_level',
              'cfb_fgd_motor_rating', 'cfb_fgd_motor_current', 'cfb_fgd_winding_temp'),
    'TC-06': ('cfb_fgd_vibration_de', 'cfb_fgd_vibration_nde', 'cfb_archive_alert_changes'),
    'TC-07': ('cfb_circ_pump_trip_record', 'cfb_circ_temp_a_quality', 'cfb_circ_temp_a', 'cfb_circ_temp_b',
              'cfb_circ_temp_c', 'cfb_cond_pressure_abs'),
    'TC-08': ('cfb_archive_review_available', 'cfb_archive_expected_binding', 'cfb_archive_observed_binding'),
    'TC-09': ('cfb_unit_running', 'cfb_archive_review_available', 'cfb_replay_variable', 'cfb_replay_archive_alert'),
    'TC-10': ('cfb_rotor_speed', 'cfb_historian_trip_alert', 'cfb_planned_stop'),
    'TC-11': ('cfb_unit_running', 'cfb_fan_bearing_vibration', 'cfb_fan_archived_alert', 'cfb_fan_sample_age'),
    'TC-12': ('cfb_qc_pressure_a', 'cfb_qc_pressure_b', 'cfb_qc_pressure_c', 'cfb_qc_unit_match', 'cfb_qc_scale_match'),
}
_FEED_METER_CONTEXT = ('cfb_feed_flow_raw_current', 'cfb_feed_flow_range_state', 'cfb_feed_flow_quality')
_FGD_OPERATION_CONTEXT = ('cfb_fgd_pump_running', 'cfb_fgd_bearing_temp_de', 'cfb_fgd_bearing_temp_nde')
SUPPORTING_CHANNELS = {
    'TC-01': ('cfb_steam_load',),
    'TC-02': ('cfb_steam_load', 'cfb_dry_cooling_bank', 'cfb_dry_cooling_work_order', 'cfb_dry_cooling_work_state'),
    'TC-03': ('cfb_feed_suction_flow', 'cfb_feed_return_flow', 'cfb_feed_return_valve_position',
              'cfb_feed_pump_running', *_FEED_METER_CONTEXT),
    'TC-04': ('cfb_feed_pump_running', 'cfb_feed_pump_speed', *_FEED_METER_CONTEXT),
    'TC-05': (*_FGD_OPERATION_CONTEXT, 'cfb_fgd_slurry_flow_estimate', 'cfb_fgd_vibration_de', 'cfb_fgd_vibration_nde'),
    'TC-06': (*_FGD_OPERATION_CONTEXT, 'cfb_fgd_alert_active', 'cfb_fgd_alert_opened_at', 'cfb_fgd_alert_closed_at',
              'cfb_fgd_vibration_de_quality', 'cfb_fgd_vibration_nde_quality', 'cfb_fgd_archive_binding'),
    'TC-07': ('cfb_circ_pump_running', 'cfb_circ_pump_shutdown_at', 'cfb_rotor_speed'),
    'TC-08': ('cfb_archive_asset_family', 'cfb_archive_measurement_point', 'cfb_archive_shared_sensor_approved',
              'cfb_archive_config_revision'),
    'TC-09': ('cfb_active_power', 'cfb_thrust_metal_temp', 'cfb_generator_bearing_temp',
              'cfb_generator_bearing_vibration', 'cfb_replay_archive_release'),
    'TC-10': (*_OPERATION, 'cfb_operations_stop_kind', 'cfb_operations_stop_at', 'cfb_trip_status',
              'cfb_trip_archive_coverage'),
    'TC-11': ('cfb_fan_running', 'cfb_fan_vibration_quality', 'cfb_boiler_feed_flow', 'cfb_spray_water_flow',
              'cfb_boiler_steam_flow', 'cfb_boiler_steam_archive_alert', 'cfb_boiler_steam_balance_residual'),
    'TC-12': ('cfb_unit_running', 'cfb_feed_pump_flow', 'cfb_feed_meter_range', *_FEED_METER_CONTEXT,
              'cfb_qc_operating_state',
              'cfb_qc_sample_timestamp', 'cfb_qc_pressure_a_quality'),
}
_QUALITY_CODES = {
    0: ('Arşivde yok veya geçersiz', 'Unavailable or invalid'),
    1: ('Geçerli', 'Valid'),
    2: ('Şüpheli veya eskimiş', 'Suspect or stale'),
}
CODE_LABELS = {
    'cfb_dry_cooling_bank': {index: (f'Bölüm {letter}', f'Bank {letter}')
                             for index, letter in enumerate('ABCD', start=1)},
    'cfb_dry_cooling_work_state': {0: ('Devrede', 'Available'), 1: ('Bakımda', 'Under maintenance')},
    'cfb_feed_flow_range_state': {0: ('Ölçüm aralığında', 'Within measurement range'),
                                  1: ('Üst aralık sınırında', 'At upper range limit')},
    **dict.fromkeys(('cfb_feed_flow_quality', 'cfb_fgd_vibration_de_quality', 'cfb_fgd_vibration_nde_quality',
                     'cfb_fan_vibration_quality', 'cfb_qc_pressure_a_quality'), _QUALITY_CODES),
    'cfb_fgd_archive_binding': {1: ('Tahrik ucu', 'Drive end'), 2: ('Karşı uç', 'Non-drive end')},
    'cfb_archive_asset_family': {1: ('Besi suyu', 'Feedwater'), 2: ('Soğutma suyu', 'Cooling water'),
                                 3: ('FGD sirkülasyonu', 'FGD recirculation'), 4: ('Ortak buhar hattı', 'Shared steam line')},
    'cfb_archive_measurement_point': {1: ('Besi pompası emişi', 'Feed pump suction'),
                                      2: ('Soğutma pompası yatağı', 'Cooling pump bearing'),
                                      3: ('FGD pompası tahrik ucu', 'FGD pump drive end'),
                                      4: ('Ortak buhar debisi', 'Shared steam flow')},
    'cfb_archive_config_revision': {1: ('Sentetik yapılandırma 1', 'Synthetic configuration 1'),
                                     2: ('Sentetik yapılandırma 2', 'Synthetic configuration 2')},
    'cfb_replay_archive_release': {1: ('Karşılaştırma ifadesi', 'Comparison expression'),
                                   2: ('İncelenen arşiv ifadesi', 'Expression under review')},
    'cfb_operations_stop_kind': {0: ('Duruş kaydı yok', 'No stop record'),
                                 1: ('Planlı duruş', 'Planned stop'), 2: ('Plansız duruş', 'Unplanned stop')},
    'cfb_qc_operating_state': {0: ('Duruş', 'Stopped'), 1: ('Üretimde', 'Generating'), 2: ('Geçiş', 'Transition')},
}
INTERMITTENT_TAGS = {
    'cfb_dry_cooling_work_order': 'no_event',
    'cfb_fgd_alert_opened_at': 'no_event',
    'cfb_fgd_alert_closed_at': 'no_event',
    'cfb_circ_pump_shutdown_at': 'no_event',
    'cfb_operations_stop_at': 'no_event',
    'cfb_qc_sample_timestamp': 'no_observation',
}

CFB_FEATURES = {
    'TC-01': (
        ('condenser_pressure_residual', 'kPa', 'Kondenser basınç farkı', 'Condenser pressure residual'),
        ('cooling_supply_residual', '°C', 'Soğutma besleme sıcaklığı farkı', 'Cooling supply temperature residual'),
        ('heat_rejection_ratio', 'ratio', 'Isı atımı oranı', 'Heat rejection ratio'),
    ),
    'TC-02': (
        ('full_surface_pressure_residual', 'kPa', 'Tam yüzey basınç referansı farkı', 'Full-surface pressure residual'),
        ('full_surface_supply_residual', '°C', 'Tam yüzey su sıcaklığı farkı', 'Full-surface supply residual'),
        ('active_surface_pressure_residual', 'kPa', 'Etkin yüzey basınç referansı farkı', 'Active-surface pressure residual'),
    ),
    'TC-03': (
        ('return_flow_excess', 'kg/s', 'Beklenenin üzerindeki dönüş debisi', 'Return flow excess'),
        ('return_fraction', 'ratio', 'Dönüş debisi payı', 'Return flow fraction'),
        ('electric_specific_feed_power', 'kJ/kg', 'Besleme kütlesi başına elektrik enerjisi', 'Electrical energy per boiler feed mass'),
    ),
    'TC-04': (
        ('pump_efficiency_from_flow', 'ratio', 'Debiden mil bazlı pompa verimi', 'Shaft-basis pump efficiency from flow'),
        ('pump_efficiency_from_enthalpy', 'ratio', 'Entalpiden pompa verimi', 'Pump efficiency from enthalpy'),
        ('pump_efficiency_agreement', 'ratio', 'Pompa verimi yöntem farkı', 'Pump efficiency method disagreement'),
        ('electric_to_hydraulic_efficiency', 'ratio', 'Elektrik girişinden hidrolik verim', 'Electrical-to-hydraulic efficiency'),
    ),
    'TC-05': (
        ('fgd_rated_current_fraction', 'ratio', 'FGD nominal akım payı', 'FGD rated current fraction'),
        ('fgd_winding_temperature_rise', '°C', 'FGD sargı sıcaklık artışı', 'FGD winding temperature rise'),
    ),
}
ARCHIVE_FEATURES = {
    'TC-06': (('alert_transitions', 'count', 'Alarm geçişi', 'Alert transitions'),
              ('bearing_end_difference', 'mm/s RMS', 'Yatak uçları titreşim farkı', 'Bearing-end vibration difference')),
    'TC-07': (('transmitter_peer_difference', '°C', 'Verici ve eş ölçüm farkı', 'Transmitter-to-peer difference'),
              ('condenser_pressure', 'kPa(a)', 'Kondenser mutlak basıncı', 'Absolute condenser pressure')),
    'TC-08': (('expected_binding', 'code', 'Beklenen eşleme', 'Expected binding'),
              ('observed_binding', 'code', 'Gözlenen eşleme', 'Observed binding')),
    'TC-09': (('replay_disagreements', 'count', 'Tekrar oynatma uyuşmazlığı', 'Replay disagreements'),),
    'TC-10': (('observed_speed_drop', 'rpm', 'Gözlenen devir düşüşü', 'Observed speed drop'),
              ('latest_rotor_speed', 'rpm', 'Son mil devri', 'Latest rotor speed')),
    'TC-11': (('fan_vibration', 'mm/s RMS', 'Fan titreşimi', 'Fan vibration'),),
    'TC-12': (('pressure_peer_offset', 'kPa', 'Eş basınç farkı', 'Pressure peer offset'),
              ('available_pressure_samples', 'count', 'Mevcut basınç örnekleri', 'Available pressure samples')),
}
FEED_CLIPPING_FEATURES = (
    ('feed_meter_clipped_samples', 'count', 'Aralık sınırındaki debi örnekleri', 'Feed flow samples at range limit'),
    ('feed_meter_range', 'kg/s', 'Debimetre üst aralığı', 'Feed flowmeter upper range'),
    ('pump_efficiency_from_enthalpy', 'ratio', 'Entalpiden pompa verimi', 'Pump efficiency from enthalpy'),
)
CONTEXT_TAGS = {
    **{case_id: ('cfb_active_power', 'cfb_ambient_temperature', 'cfb_crosswind_speed') for case_id in CASES[:2]},
    **{case_id: ('cfb_active_power', 'cfb_ambient_temperature', 'cfb_feed_pump_flow') for case_id in CASES[2:4]},
    'TC-05': ('cfb_active_power', 'cfb_fgd_slurry_density', 'cfb_fgd_absorber_level'),
}
RULE_SETTINGS = {
    'TC-06': {'maximum_alert_changes': 6, 'end_mismatch_mm_s': 0.24},
    'TC-07': {'temperature_difference_c': 4.0},
    'TC-08': {},
    'TC-09': {'replay_threshold': 1.65, 'minimum_disagreements': 3},
    'TC-10': {'low_speed_rpm': 2790, 'speed_drop_rpm': 175},
    'TC-11': {'archive_threshold_mm_s': 2.45, 'maximum_sample_age_s': 60},
    'TC-12': {'minimum_gap_samples': 2, 'offset_kpa': 0.37, 'peer_activity_kpa': 0.04},
}


class InsufficientData(ValueError):
    pass


class NotApplicable(ValueError):
    pass


class FeedMeterClipping(InsufficientData):
    def __init__(self, features):
        super().__init__('feed_flowmeter_range_reached')
        self.features = features


def case_channels(case_id):
    if not isinstance(case_id, str) or case_id not in CHANNELS:
        raise ValueError('Unknown CFB case')
    return (*CHANNELS[case_id], CONTINUITY)


def case_context_channels(case_id):
    case_channels(case_id)
    return SUPPORTING_CHANNELS[case_id]


def case_display_channels(case_id):
    return (*case_channels(case_id), *case_context_channels(case_id))


def channel_inventory():
    rows = []
    for number, (key, (unit, tr, en)) in enumerate(SIGNALS.items(), start=1):
        scoring = [case_id for case_id in CASES if key in case_channels(case_id)]
        context = [case_id for case_id in CASES if key in case_context_channels(case_id)]
        row = {'tag': key, 'signal': key, 'sensor_id': f'CFB-S{number:02}', 'unit': unit,
               'tr': tr, 'en': en, 'source': SOURCE, 'version': CATALOG_VERSION,
               'cases': sorted(set(scoring) | set(context)), 'scoring_cases': scoring, 'context_cases': context}
        if key in CODE_LABELS:
            row['codes'] = {str(code): {'tr': tr, 'en': en} for code, (tr, en) in CODE_LABELS[key].items()}
        if key in INTERMITTENT_TAGS:
            row.update(intermittent=True, absence=INTERMITTENT_TAGS[key])
        rows.append(row)
    return rows


def _measures(case_id, frames, optional=()):
    channels = CHANNELS[case_id]
    series = {tag: tuple(frame.get(tag) for frame in frames) for tag in channels}
    if any(None in values for tag, values in series.items() if tag not in optional):
        raise InsufficientData('required_channel_missing')
    if any(value not in (0, 1) for tag, values in series.items() if SIGNALS[tag][0] == '0/1' for value in values):
        raise InsufficientData('invalid_archive_state')
    return series


def operational_window(case_id, frames):
    signals = _measures(case_id, frames)
    if min(signals['cfb_unit_running']) == 0:
        raise NotApplicable('unit_stopped_or_transition')
    working_power = signals['cfb_active_power']
    if min(working_power) < 42 or max(working_power) - min(working_power) > 16:
        raise NotApplicable('outside_steady_load_envelope')
    mean = {key: fmean(values) for key, values in signals.items()}
    context = tuple(mean[key] for key in CONTEXT_TAGS[case_id])
    if case_id in ('TC-01', 'TC-02'):
        features = _cooling_features(case_id, mean)
    elif case_id in ('TC-03', 'TC-04'):
        features = _feed_features(case_id, mean, signals)
    else:
        rating = mean['cfb_fgd_motor_rating']
        if rating <= 0 or mean['cfb_fgd_slurry_density'] < 1000 or mean['cfb_fgd_absorber_level'] <= 0:
            raise InsufficientData('invalid_fgd_process_context')
        if mean['cfb_fgd_motor_current'] < 0.05 * rating:
            raise NotApplicable('fgd_motor_not_under_load')
        features = (mean['cfb_fgd_motor_current'] / rating,
                    mean['cfb_fgd_winding_temp'] - mean['cfb_ambient_temperature'])
    return tuple(round(value, 9) for value in context), tuple(round(value, 9) for value in features)


def _cooling_features(case_id, m):
    louver, surface = m['cfb_cooling_louver_open'], m['cfb_active_dry_surface']
    if not 0.72 <= louver <= 1:
        raise NotApplicable('outside_dry_cooling_louver_envelope')
    cool_flow, pressure = m['cfb_cooling_water_flow'], m['cfb_cond_pressure_abs']
    returned, supply = m['cfb_cooling_return_temp'], m['cfb_cooling_supply_temp']
    if (not 0.45 <= surface <= 1 or not 0 <= m['cfb_crosswind_speed'] <= 18 or cool_flow <= 0
            or returned <= supply or pressure <= 0):
        raise InsufficientData('invalid_cooling_process_context')
    args = (m['cfb_ambient_temperature'], m['cfb_active_power'], m['cfb_crosswind_speed'],
            louver, m['cfb_deluge_active'], cool_flow)
    active_supply, active_return, active_pressure = cooling_state(*args, surface)
    if case_id == 'TC-01':
        return pressure - active_pressure, supply - active_supply, (returned - supply) / (active_return - active_supply)
    full_supply, _, full_pressure = cooling_state(*args, 1.0)
    return pressure - full_pressure, supply - full_supply, pressure - active_pressure


def _feed_features(case_id, m, signals):
    flow, electrical = m['cfb_feed_pump_flow'], m['cfb_feed_motor_power']
    if min(signals['cfb_feed_meter_range']) <= 0 or flow <= 0 or electrical <= 0:
        raise InsufficientData('invalid_feed_measurement_boundary')
    clipped = sum(flow_value >= CLIP_FRACTION * limit for flow_value, limit
                  in zip(signals['cfb_feed_pump_flow'], signals['cfb_feed_meter_range'], strict=True))
    if clipped:
        if case_id != 'TC-04' or clipped < CLIP_MIN_SAMPLES:
            raise InsufficientData('feed_flowmeter_range_reached')
        boundary = _feed_enthalpy_estimate(m)
        features = {'feed_meter_clipped_samples': clipped, 'feed_meter_range': m['cfb_feed_meter_range']}
        if boundary is not None:
            _, _, thermal_efficiency = boundary
            if 0.2 < thermal_efficiency < 1.05:
                features['pump_efficiency_from_enthalpy'] = round(thermal_efficiency, 9)
        raise FeedMeterClipping(features)
    if case_id == 'TC-03':
        boiler, spray = m['cfb_boiler_feed_flow'], m['cfb_spray_water_flow']
        if boiler <= 0 or spray < 0:
            raise InsufficientData('invalid_feed_measurement_boundary')
        residual = flow - boiler - spray
        normal_return = 2.8 + max(0.0, 0.59 - m['cfb_active_power'] / RATED_POWER) * 99
        return residual - normal_return, residual / flow, electrical / (boiler + spray)
    motor = m['cfb_feed_motor_efficiency']
    boundary = _feed_enthalpy_estimate(m)
    if boundary is None or not 0.8 <= motor <= 1:
        raise InsufficientData('invalid_feed_measurement_boundary')
    rise, _, thermal_efficiency = boundary
    hydraulic = pump_hydraulic_kw(flow, rise)
    shaft_efficiency = hydraulic / (electrical * motor)
    electric_efficiency = hydraulic / electrical
    if not all(0.2 < number < 1.05 for number in (shaft_efficiency, thermal_efficiency, electric_efficiency)):
        raise InsufficientData('invalid_pump_efficiency_range')
    return shaft_efficiency, thermal_efficiency, shaft_efficiency - thermal_efficiency, electric_efficiency


def _feed_enthalpy_estimate(m):
    rise = m['cfb_feed_discharge_pressure'] - m['cfb_feed_suction_pressure']
    enthalpy = pump_enthalpy_rise(m['cfb_feed_suction_temp'], m['cfb_feed_discharge_temp'], rise)
    if rise <= 0 or enthalpy <= 0:
        return None
    return rise, enthalpy, pump_hydraulic_kw(1.0, rise) / enthalpy


def _archive_result(reasons, features):
    return {'status': 'ok', 'score': float(bool(reasons)), 'anomaly': bool(reasons),
            'regime': None, 'threshold': None, 'reasons': reasons, 'features': features}


def archive_window(case_id, frames, settings):
    optional = ('cfb_qc_pressure_a',) if case_id == 'TC-12' else ()
    s = _measures(case_id, frames, optional)
    latest = frames[-1]
    if case_id == 'TC-06':
        counts = s['cfb_archive_alert_changes']
        increments = [b - a for a, b in zip(counts[:-1], counts[1:], strict=True)]
        if any(delta < 0 or not float(delta).is_integer() for delta in increments):
            raise InsufficientData('invalid_archive_counter')
        changes = sum(increments)
        difference = abs(fmean(s['cfb_fgd_vibration_de']) - fmean(s['cfb_fgd_vibration_nde']))
        reasons = ['rapid_archive_transitions'] if changes > settings['maximum_alert_changes'] else []
        if reasons and difference >= settings['end_mismatch_mm_s']:
            reasons.append('bearing_ends_diverge')
        return _archive_result(reasons, {'alert_transitions': changes, 'bearing_end_difference': difference})
    if case_id == 'TC-07':
        if not latest['cfb_circ_pump_trip_record']:
            raise NotApplicable('no_pump_trip_record')
        peers = fmean((latest['cfb_circ_temp_b'], latest['cfb_circ_temp_c']))
        delta = abs(latest['cfb_circ_temp_a'] - peers)
        suspect = not latest['cfb_circ_temp_a_quality'] and delta >= settings['temperature_difference_c']
        return _archive_result(['instrument_deviation_candidate'] if suspect else [],
                               {'transmitter_peer_difference': delta,
                                'condenser_pressure': latest['cfb_cond_pressure_abs']})
    if case_id in ('TC-08', 'TC-09') and not latest['cfb_archive_review_available']:
        raise InsufficientData('archive_context_unavailable')
    if case_id == 'TC-08':
        expected = latest['cfb_archive_expected_binding']
        actual = latest['cfb_archive_observed_binding']
        if min(expected, actual) < 1 or not all(float(x).is_integer() for x in (expected, actual)):
            raise InsufficientData('invalid_archive_binding')
        return _archive_result(['archive_binding_mismatch'] if expected != actual else [],
                               {'expected_binding': expected, 'observed_binding': actual})
    if case_id == 'TC-09':
        flags = [(value >= settings['replay_threshold'] and bool(running)) != bool(archived)
                 for value, running, archived in zip(s['cfb_replay_variable'], s['cfb_unit_running'],
                                                      s['cfb_replay_archive_alert'], strict=True)]
        count = sum(flags)
        return _archive_result(['archive_replay_disagrees'] if count >= settings['minimum_disagreements'] else [],
                               {'replay_disagreements': count})
    if case_id == 'TC-10':
        if latest['cfb_planned_stop']:
            raise NotApplicable('planned_stop_scope')
        peak = max(s['cfb_rotor_speed'])
        if peak < settings['low_speed_rpm'] + settings['speed_drop_rpm']:
            raise NotApplicable('no_observed_stop_transition')
        drop = peak - latest['cfb_rotor_speed']
        stop = latest['cfb_rotor_speed'] <= settings['low_speed_rpm'] or drop >= settings['speed_drop_rpm']
        recorded = any(s['cfb_historian_trip_alert'])
        return _archive_result(['historian_trip_alert_missing'] if stop and not recorded else [],
                               {'observed_speed_drop': drop, 'latest_rotor_speed': latest['cfb_rotor_speed']})
    if case_id == 'TC-11':
        if latest['cfb_fan_sample_age'] > settings['maximum_sample_age_s']:
            raise InsufficientData('fan_measurement_stale')
        if not latest['cfb_unit_running']:
            raise NotApplicable('unit_stopped_or_transition')
        vibration = fmean(s['cfb_fan_bearing_vibration'])
        absent = not any(s['cfb_fan_archived_alert'])
        return _archive_result(['fan_archive_alert_missing'] if vibration >= settings['archive_threshold_mm_s'] and absent else [],
                               {'fan_vibration': vibration})
    return _quality_window(s, settings)



def _quality_window(s, settings):
    reasons = []
    for signal, reason in (('cfb_qc_unit_match', 'archive_unit_mismatch'), ('cfb_qc_scale_match', 'archive_scale_mismatch')):
        if 0 in s[signal]:
            reasons.append(reason)
    target = s['cfb_qc_pressure_a']
    available = [(reading, (left + right) / 2) for reading, left, right in
                 zip(target, s['cfb_qc_pressure_b'], s['cfb_qc_pressure_c'], strict=True) if reading is not None]
    if len(target) - len(available) >= settings['minimum_gap_samples']:
        reasons.append('pressure_samples_missing')
    offset = median(reading - peer for reading, peer in available) if available else 0.0
    if available and abs(offset) > settings['offset_kpa']:
        reasons.append('pressure_peer_offset')
    if len(available) >= 4:
        target_values, peers = zip(*available, strict=True)
        if max(target_values) == min(target_values) and max(peers) - min(peers) > settings['peer_activity_kpa']:
            reasons.append('pressure_value_frozen')
    return _archive_result(reasons, {'pressure_peer_offset': offset, 'available_pressure_samples': len(available)})


def feature_inventory(case_id):
    fields = CFB_FEATURES[case_id] if case_id in CFB_FEATURES else ARCHIVE_FEATURES[case_id]
    return [{'key': key, 'unit': unit, 'tr': tr, 'en': en}
            for key, unit, tr, en in fields]


def clipping_inventory():
    return [{'key': key, 'unit': unit, 'tr': tr, 'en': en} for key, unit, tr, en in FEED_CLIPPING_FEATURES]
