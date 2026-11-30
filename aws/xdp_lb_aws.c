#include <linux/bpf.h>
#include <linux/if_ether.h>
#include <linux/ip.h>
#include <linux/tcp.h>
#include <linux/in.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_endian.h>

// Passados via -D na compilação (ex: -DCLIENT_IP=0x0a00000a)
#ifndef CLIENT_IP
#define CLIENT_IP  0x0a00000a
#endif
#ifndef LB_IP
#define LB_IP      0x0a000014
#endif
#ifndef BACKEND_IP
#define BACKEND_IP 0x0a00001e
#endif

#define LB_PORT      8080
#define BACKEND_PORT 80

static __always_inline __u16 csum_fold_helper(__u64 csum) {
    #pragma unroll
    for (int i = 0; i < 4; i++) {
        if (csum >> 16)
            csum = (csum & 0xffff) + (csum >> 16);
    }
    return ~csum;
}

static __always_inline void update_csum32(__sum16 *csum, __be32 old_val, __be32 new_val) {
    __u32 sum = (~((__u32)*csum)) & 0xffff;
    sum += (~old_val) & 0xffff;
    sum += (~old_val >> 16) & 0xffff;
    sum += new_val & 0xffff;
    sum += (new_val >> 16) & 0xffff;
    *csum = csum_fold_helper(sum);
}

static __always_inline void update_csum16(__sum16 *csum, __be16 old_val, __be16 new_val) {
    __u32 sum = (~((__u32)*csum)) & 0xffff;
    sum += (~((__u32)old_val)) & 0xffff;
    sum += (__u32)new_val & 0xffff;
    *csum = csum_fold_helper(sum);
}

static __always_inline void swap_macs(struct ethhdr *eth) {
    unsigned char tmp[ETH_ALEN];
    __builtin_memcpy(tmp, eth->h_dest, ETH_ALEN);
    __builtin_memcpy(eth->h_dest, eth->h_source, ETH_ALEN);
    __builtin_memcpy(eth->h_source, tmp, ETH_ALEN);
}

SEC("xdp/lb")
int xdp_load_balancer(struct xdp_md *ctx) {
    void *data_end = (void *)(long)ctx->data_end;
    void *data     = (void *)(long)ctx->data;

    struct ethhdr *eth = data;
    if ((void *)(eth + 1) > data_end)
        return XDP_PASS;

    if (eth->h_proto != bpf_htons(ETH_P_IP))
        return XDP_PASS;

    struct iphdr *iph = (void *)(eth + 1);
    if ((void *)(iph + 1) > data_end)
        return XDP_PASS;

    if (iph->protocol != IPPROTO_TCP || iph->ihl != 5)
        return XDP_PASS;

    struct tcphdr *tcph = (void *)(iph + 1);
    if ((void *)(tcph + 1) > data_end)
        return XDP_PASS;

    __be32 client_ip  = bpf_htonl(CLIENT_IP);
    __be32 lb_ip      = bpf_htonl(LB_IP);
    __be32 backend_ip = bpf_htonl(BACKEND_IP);
    __be16 lb_port      = bpf_htons(LB_PORT);
    __be16 backend_port = bpf_htons(BACKEND_PORT);

    // 1. IDA: Client -> LB:8080  ==>  LB -> Backend:80
    if (iph->saddr == client_ip && iph->daddr == lb_ip && tcph->dest == lb_port) {
        update_csum32(&iph->check, client_ip, lb_ip);
        update_csum32(&iph->check, lb_ip, backend_ip);
        update_csum32(&tcph->check, client_ip, lb_ip);
        update_csum32(&tcph->check, lb_ip, backend_ip);
        update_csum16(&tcph->check, lb_port, backend_port);

        iph->saddr = lb_ip;
        iph->daddr = backend_ip;
        tcph->dest = backend_port;

        swap_macs(eth);
        return XDP_TX;
    }

    // 2. VOLTA: Backend:80 -> LB  ==>  LB:8080 -> Client
    if (iph->saddr == backend_ip && iph->daddr == lb_ip && tcph->source == backend_port) {
        update_csum32(&iph->check, backend_ip, lb_ip);
        update_csum32(&iph->check, lb_ip, client_ip);
        update_csum32(&tcph->check, backend_ip, lb_ip);
        update_csum32(&tcph->check, lb_ip, client_ip);
        update_csum16(&tcph->check, backend_port, lb_port);

        iph->saddr   = lb_ip;
        iph->daddr   = client_ip;
        tcph->source = lb_port;

        swap_macs(eth);
        return XDP_TX;
    }

    return XDP_PASS;
}

char _license[] SEC("license") = "GPL";