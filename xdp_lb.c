#include <linux/bpf.h>
#include <linux/if_ether.h>
#include <linux/ip.h>
#include <linux/tcp.h>
#include <linux/in.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_endian.h>

#ifndef AF_INET
#define AF_INET 2
#endif

// IPs da topologia: LB = 10.0.1.2, Backend = 10.0.2.1
#define LB_IP      0x0a000102
#define BACKEND_IP 0x0a000201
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

SEC("xdp/lb")
int xdp_load_balancer(struct xdp_md *ctx) {
    void *data_end = (void *)(long)ctx->data_end;
    void *data     = (void *)(long)ctx->data;

    // 1. Validar cabeçalho Ethernet
    struct ethhdr *eth = data;
    if ((void *)(eth + 1) > data_end)
        return XDP_PASS;

    if (eth->h_proto != bpf_htons(ETH_P_IP))
        return XDP_PASS;

    // 2. Validar cabeçalho IPv4 (sem opções extra, ihl == 5)
    struct iphdr *iph = (void *)(eth + 1);
    if ((void *)(iph + 1) > data_end)
        return XDP_PASS;

    if (iph->protocol != IPPROTO_TCP || iph->ihl != 5)
        return XDP_PASS;

    // 3. Validar cabeçalho TCP
    struct tcphdr *tcph = (void *)(iph + 1);
    if ((void *)(tcph + 1) > data_end)
        return XDP_PASS;

    __be32 lb_ip      = bpf_htonl(LB_IP);
    __be32 backend_ip = bpf_htonl(BACKEND_IP);
    __be16 lb_port      = bpf_htons(LB_PORT);
    __be16 backend_port = bpf_htons(BACKEND_PORT);

    // 4. Tráfego de IDA: Cliente -> LB (10.0.1.2:8080) => redirecionar para Backend (10.0.2.1:80)
    if (iph->daddr == lb_ip && tcph->dest == lb_port) {
        update_csum32(&iph->check, lb_ip, backend_ip);
        update_csum32(&tcph->check, lb_ip, backend_ip);
        update_csum16(&tcph->check, lb_port, backend_port);

        iph->daddr = backend_ip;
        tcph->dest = backend_port;
    }
    // 5. Tráfego de VOLTA: Backend (10.0.2.1:80) -> Cliente => mascarar origem como LB (10.0.1.2:8080)
    else if (iph->saddr == backend_ip && tcph->source == backend_port) {
        update_csum32(&iph->check, backend_ip, lb_ip);
        update_csum32(&tcph->check, backend_ip, lb_ip);
        update_csum16(&tcph->check, backend_port, lb_port);

        iph->saddr   = lb_ip;
        tcph->source = lb_port;
    } else {
        return XDP_PASS;
    }

    // 6. Consultar tabela de rotas e ARP do kernel para descobrir interface de saída e MACs
    struct bpf_fib_lookup fib_params = {};
    fib_params.family      = AF_INET;
    fib_params.tos         = iph->tos;
    fib_params.l4_protocol = iph->protocol;
    fib_params.tot_len     = bpf_ntohs(iph->tot_len);
    fib_params.ipv4_src    = iph->saddr;
    fib_params.ipv4_dst    = iph->daddr;
    fib_params.ifindex     = ctx->ingress_ifindex;

    int rc = bpf_fib_lookup(ctx, &fib_params, sizeof(fib_params), 0);
    if (rc == BPF_FIB_LKUP_RET_SUCCESS) {
        __builtin_memcpy(eth->h_dest, fib_params.dmac, ETH_ALEN);
        __builtin_memcpy(eth->h_source, fib_params.smac, ETH_ALEN);
        return bpf_redirect(fib_params.ifindex, 0);
    }

    return XDP_PASS;
}

// Programa dummy para ativar o modo XDP nativo nas pontas veth do cliente e backend
SEC("xdp/pass")
int xdp_pass_prog(struct xdp_md *ctx) {
    return XDP_PASS;
}

char _license[] SEC("license") = "GPL";
