/* -*- P4_16 -*-
 * Trabalho 2 - Telemetria em Switch P4
 * Abordagem: clonagem de pacotes para controlador/coletor.
 * Janela: a cada WINDOW_PACKETS pacotes IPv4 observados no switch.
 */
#include <core.p4>
#include <v1model.p4>

const bit<16> TYPE_IPV4      = 0x0800;
const bit<16> TYPE_TELEMETRY = 0x6666;
const bit<8>  TYPE_UDP       = 0x11;
const bit<9>  CPU_PORT       = 3;      // porta ligada ao coletor h3
const bit<32> WINDOW_PACKETS = 10;     // janela de observacao por numero de pacotes
const bit<32> REG_INDEX      = 0;      // contadores agregados do switch
const bit<32> CLONE_SESSION  = 500;
const bit<8>  SWITCH_ID      = 1;

#define PKT_INSTANCE_TYPE_NORMAL        0
#define PKT_INSTANCE_TYPE_INGRESS_CLONE 1
#define COPY_FIELD_LIST 1

typedef bit<48> mac_addr_t;
typedef bit<32> ipv4_addr_t;
typedef bit<9>  egress_spec_t;

header ethernet_t {
    mac_addr_t dst_addr;
    mac_addr_t src_addr;
    bit<16> ether_type;
}

header ipv4_t {
    bit<4>  version;
    bit<4>  ihl;
    bit<8>  diffserv;
    bit<16> total_len;
    bit<16> identification;
    bit<3>  flags;
    bit<13> frag_offset;
    bit<8>  ttl;
    bit<8>  protocol;
    bit<16> hdr_checksum;
    ipv4_addr_t src_addr;
    ipv4_addr_t dst_addr;
}

header udp_t {
    bit<16> src_port;
    bit<16> dst_port;
    bit<16> len;
    bit<16> checksum;
}

/* Pacote exportado ao coletor.
 * Campos exportados:
 * - window_id: identificador sequencial da janela
 * - packet_count: numero de pacotes IPv4 observados na janela
 * - byte_count: numero de bytes observados na janela
 * - min_ttl: menor TTL observado na janela
 * - udp_count: quantidade de pacotes UDP observados na janela
 */
header telemetry_t {
    bit<8>  switch_id;
    bit<32> window_id;
    bit<32> packet_count;
    bit<32> byte_count;
    bit<8>  min_ttl;
    bit<32> udp_count;
}

struct metadata_t {
    @field_list(COPY_FIELD_LIST) bit<1>  emit_report;
    @field_list(COPY_FIELD_LIST) bit<32> report_window_id;
    @field_list(COPY_FIELD_LIST) bit<32> report_packets;
    @field_list(COPY_FIELD_LIST) bit<32> report_bytes;
    @field_list(COPY_FIELD_LIST) bit<8>  report_min_ttl;
    @field_list(COPY_FIELD_LIST) bit<32> report_udp_count;
}

struct headers_t {
    ethernet_t ethernet;
    telemetry_t telemetry;
    ipv4_t ipv4;
    udp_t udp;
}

parser MyParser(packet_in packet,
                out headers_t hdr,
                inout metadata_t meta,
                inout standard_metadata_t standard_metadata) {
    state start {
        transition parse_ethernet;
    }

    state parse_ethernet {
        packet.extract(hdr.ethernet);
        transition select(hdr.ethernet.ether_type) {
            TYPE_IPV4: parse_ipv4;
            default: accept;
        }
    }

    state parse_ipv4 {
        packet.extract(hdr.ipv4);
        transition select(hdr.ipv4.protocol) {
            TYPE_UDP: parse_udp;
            default: accept;
        }
    }

    state parse_udp {
        packet.extract(hdr.udp);
        transition accept;
    }
}

control MyVerifyChecksum(inout headers_t hdr, inout metadata_t meta) {
    apply { }
}

control MyIngress(inout headers_t hdr,
                  inout metadata_t meta,
                  inout standard_metadata_t standard_metadata) {

    register<bit<32>>(1) packet_counter;
    register<bit<32>>(1) byte_counter;
    register<bit<32>>(1) udp_counter;
    register<bit<32>>(1) window_counter;
    register<bit<8>>(1)  min_ttl_reg;

    action drop() {
        mark_to_drop(standard_metadata);
    }

    action ipv4_forward(mac_addr_t dst_addr, egress_spec_t port) {
        standard_metadata.egress_spec = port;
        hdr.ethernet.src_addr = hdr.ethernet.dst_addr;
        hdr.ethernet.dst_addr = dst_addr;
        hdr.ipv4.ttl = hdr.ipv4.ttl - 1;
    }

    table ipv4_lpm {
        key = { hdr.ipv4.dst_addr: lpm; }
        actions = { ipv4_forward; drop; NoAction; }
        size = 1024;
        default_action = drop();
    }

    apply {
        meta.emit_report = 0;

        if (hdr.ipv4.isValid()) {
            ipv4_lpm.apply();

            bit<32> pkt_count;
            bit<32> byte_count;
            bit<32> udp_count;
            bit<32> window_id;
            bit<8> min_ttl;

            packet_counter.read(pkt_count, REG_INDEX);
            byte_counter.read(byte_count, REG_INDEX);
            udp_counter.read(udp_count, REG_INDEX);
            window_counter.read(window_id, REG_INDEX);
            min_ttl_reg.read(min_ttl, REG_INDEX);

            if (pkt_count == 0) {
                min_ttl = hdr.ipv4.ttl;
            } else if (hdr.ipv4.ttl < min_ttl) {
                min_ttl = hdr.ipv4.ttl;
            }

            pkt_count = pkt_count + 1;
            byte_count = byte_count + (bit<32>) standard_metadata.packet_length;
            if (hdr.udp.isValid()) {
                udp_count = udp_count + 1;
            }

            if (pkt_count >= WINDOW_PACKETS) {
                window_id = window_id + 1;

                meta.emit_report = 1;
                meta.report_window_id = window_id;
                meta.report_packets = pkt_count;
                meta.report_bytes = byte_count;
                meta.report_min_ttl = min_ttl;
                meta.report_udp_count = udp_count;

                clone_preserving_field_list(CloneType.I2E, CLONE_SESSION, COPY_FIELD_LIST);

                packet_counter.write(REG_INDEX, 0);
                byte_counter.write(REG_INDEX, 0);
                udp_counter.write(REG_INDEX, 0);
                min_ttl_reg.write(REG_INDEX, 255);
                window_counter.write(REG_INDEX, window_id);
            } else {
                packet_counter.write(REG_INDEX, pkt_count);
                byte_counter.write(REG_INDEX, byte_count);
                udp_counter.write(REG_INDEX, udp_count);
                min_ttl_reg.write(REG_INDEX, min_ttl);
            }
        }
    }
}

control MyEgress(inout headers_t hdr,
                 inout metadata_t meta,
                 inout standard_metadata_t standard_metadata) {
    apply {
        if (standard_metadata.instance_type == PKT_INSTANCE_TYPE_INGRESS_CLONE && meta.emit_report == 1) {
            standard_metadata.egress_spec = CPU_PORT;

            hdr.ethernet.src_addr = 0x080000000100;
            hdr.ethernet.dst_addr = 0x080000000333;
            hdr.ethernet.ether_type = TYPE_TELEMETRY;

            hdr.telemetry.setValid();
            hdr.telemetry.switch_id = SWITCH_ID;
            hdr.telemetry.window_id = meta.report_window_id;
            hdr.telemetry.packet_count = meta.report_packets;
            hdr.telemetry.byte_count = meta.report_bytes;
            hdr.telemetry.min_ttl = meta.report_min_ttl;
            hdr.telemetry.udp_count = meta.report_udp_count;

            hdr.ipv4.setInvalid();
            hdr.udp.setInvalid();
            truncate(32); // Ethernet 14B + telemetria 18B
        }
    }
}

control MyComputeChecksum(inout headers_t hdr, inout metadata_t meta) {
    apply {
        update_checksum(
            hdr.ipv4.isValid(),
            { hdr.ipv4.version,
              hdr.ipv4.ihl,
              hdr.ipv4.diffserv,
              hdr.ipv4.total_len,
              hdr.ipv4.identification,
              hdr.ipv4.flags,
              hdr.ipv4.frag_offset,
              hdr.ipv4.ttl,
              hdr.ipv4.protocol,
              hdr.ipv4.src_addr,
              hdr.ipv4.dst_addr },
            hdr.ipv4.hdr_checksum,
            HashAlgorithm.csum16);
    }
}

control MyDeparser(packet_out packet, in headers_t hdr) {
    apply {
        packet.emit(hdr.ethernet);
        packet.emit(hdr.telemetry);
        packet.emit(hdr.ipv4);
        packet.emit(hdr.udp);
    }
}

V1Switch(
    MyParser(),
    MyVerifyChecksum(),
    MyIngress(),
    MyEgress(),
    MyComputeChecksum(),
    MyDeparser()
) main;
