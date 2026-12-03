package com.datatech.datalaw.service;

import com.datatech.datalaw.entity.dto.AnaliseDecisoes;
import com.datatech.datalaw.entity.dto.AnaliseDecisoes.Decisao;
import com.datatech.datalaw.entity.dto.AnaliseDecisoes.FundamentoCitado;
import com.datatech.datalaw.entity.dto.AnaliseDecisoes.Fundamento;
import com.datatech.datalaw.entity.dto.AnaliseDecisoes.TeseVencedora;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Date;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Reads the structured analysis of the e-SAJ rulings (silver.decisao_esaj*) for a topic. */
@Service
public class AnaliseDecisoesService {

    private static final int LIMITE_DECISOES = 30;
    private static final int LIMITE_TESES = 6;
    private static final int LIMITE_FUNDAMENTOS = 15;
    private static final String FILTRO_TEMA =
            " replace(lower(d.assunto_nome), ' ', '') LIKE '%' || replace(lower(?), ' ', '') || '%' "
                    + "AND NOT EXISTS (SELECT 1 FROM silver.processo p WHERE p.tribunal_sigla = 'TJSP' "
                    + "AND p.nivel_sigilo > 0 AND p.numero_processo IN (d.numero_processo, "
                    + "translate(d.numero_processo, '.-', '')))";

    private final JdbcTemplate jdbc;

    public AnaliseDecisoesService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public AnaliseDecisoes obter(String tema) {
        try {
            return consultar(tema);
        } catch (DataAccessException e) {
            org.slf4j.LoggerFactory.getLogger(AnaliseDecisoesService.class)
                    .warn("Análise das decisões indisponível: {}", e.getMostSpecificCause().getMessage());
            // Tables not created yet in this database: the page keeps working without the analysis.
            return new AnaliseDecisoes(0, 0, 0, 0, 0, null, null, List.of(), List.of(), List.of(), List.of(),
                    List.of());
        }
    }

    private AnaliseDecisoes consultar(String tema) {
        Map<String, Object> t = jdbc.queryForMap("""
                SELECT count(*) AS total,
                       count(*) FILTER (WHERE a.favorecido = 'polo_ativo') AS ativo,
                       count(*) FILTER (WHERE a.favorecido = 'polo_passivo') AS passivo,
                       count(*) FILTER (WHERE a.favorecido = 'ambos') AS parciais
                FROM silver.decisao_esaj d JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                WHERE """ + FILTRO_TEMA, tema);
        int total = ((Number) t.get("total")).intValue();
        int ativo = ((Number) t.get("ativo")).intValue();
        int passivo = ((Number) t.get("passivo")).intValue();
        int parciais = ((Number) t.get("parciais")).intValue();
        int comResultado = ativo + passivo + parciais;

        List<TeseVencedora> teseAtivo = jdbc.query("""
                SELECT coalesce(a.entendimento, a.tese_polo_ativo) AS tese, d.numero_processo, a.resultado
                FROM silver.decisao_esaj d JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                WHERE a.favorecido = 'polo_ativo' AND coalesce(a.entendimento, a.tese_polo_ativo) IS NOT NULL
                  AND """ + FILTRO_TEMA + " ORDER BY d.data_disponibilizacao DESC NULLS LAST LIMIT " + LIMITE_TESES,
                (rs, i) -> new TeseVencedora(rs.getString(1), rs.getString(2), rs.getString(3)), tema);
        List<TeseVencedora> tesePassivo = jdbc.query("""
                SELECT coalesce(a.tese_polo_passivo, a.entendimento) AS tese, d.numero_processo, a.resultado
                FROM silver.decisao_esaj d JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                WHERE a.favorecido = 'polo_passivo' AND coalesce(a.tese_polo_passivo, a.entendimento) IS NOT NULL
                  AND """ + FILTRO_TEMA + " ORDER BY d.data_disponibilizacao DESC NULLS LAST LIMIT " + LIMITE_TESES,
                (rs, i) -> new TeseVencedora(rs.getString(1), rs.getString(2), rs.getString(3)), tema);

        List<FundamentoCitado> fundamentos = jdbc.query("""
                SELECT f.categoria, f.identificador, count(DISTINCT d.numero_processo) AS citacoes,
                       count(DISTINCT d.numero_processo) FILTER (WHERE a.favorecido = 'polo_ativo') AS ativo,
                       count(DISTINCT d.numero_processo) FILTER (WHERE a.favorecido = 'polo_passivo') AS passivo
                FROM silver.decisao_esaj d
                JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                JOIN silver.decisao_esaj_fundamento f ON f.documento = d.documento
                WHERE f.categoria <> 'legislacao' AND """ + FILTRO_TEMA + """
                GROUP BY f.categoria, f.identificador
                ORDER BY citacoes DESC, f.identificador LIMIT """ + " " + LIMITE_FUNDAMENTOS,
                (rs, i) -> new FundamentoCitado(rs.getString(1), rs.getString(2), rs.getInt(3), rs.getInt(4),
                        rs.getInt(5)), tema);
        List<FundamentoCitado> leis = jdbc.query("""
                SELECT f.categoria, f.identificador, count(DISTINCT d.numero_processo) AS citacoes,
                       count(DISTINCT d.numero_processo) FILTER (WHERE a.favorecido = 'polo_ativo') AS ativo,
                       count(DISTINCT d.numero_processo) FILTER (WHERE a.favorecido = 'polo_passivo') AS passivo
                FROM silver.decisao_esaj d
                JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                JOIN silver.decisao_esaj_fundamento f ON f.documento = d.documento
                WHERE f.categoria = 'legislacao' AND """ + FILTRO_TEMA + """
                GROUP BY f.categoria, f.identificador
                ORDER BY citacoes DESC, f.identificador LIMIT 8""",
                (rs, i) -> new FundamentoCitado(rs.getString(1), rs.getString(2), rs.getInt(3), rs.getInt(4),
                        rs.getInt(5)), tema);
        List<FundamentoCitado> todosFundamentos = new ArrayList<>(fundamentos);
        todosFundamentos.addAll(leis);

        Map<String, Decisao> decisoes = new LinkedHashMap<>();
        Map<String, List<Fundamento>> porDocumento = new LinkedHashMap<>();
        jdbc.query("""
                SELECT d.documento, d.numero_processo, d.vara, d.comarca, d.data_disponibilizacao,
                       a.polo_ativo, a.polo_passivo, a.tese_polo_ativo, a.tese_polo_passivo, a.tese_julgador,
                       a.entendimento, a.resultado, a.favorecido, a.trecho_dispositivo
                FROM silver.decisao_esaj d JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                WHERE """ + FILTRO_TEMA + """
                ORDER BY (a.favorecido <> 'nenhum') DESC, d.data_disponibilizacao DESC NULLS LAST LIMIT """
                + " " + LIMITE_DECISOES, rs -> {
                    String documento = rs.getString("documento");
                    Date data = rs.getDate("data_disponibilizacao");
                    List<Fundamento> lista = new ArrayList<>();
                    porDocumento.put(documento, lista);
                    decisoes.put(documento, new Decisao(rs.getString("numero_processo"), rs.getString("vara"),
                            rs.getString("comarca"), data == null ? null : data.toLocalDate(),
                            rs.getString("polo_ativo"), rs.getString("polo_passivo"),
                            rs.getString("tese_polo_ativo"), rs.getString("tese_polo_passivo"),
                            rs.getString("tese_julgador"), rs.getString("entendimento"), rs.getString("resultado"),
                            rs.getString("favorecido"), rs.getString("trecho_dispositivo"), lista));
                }, tema);
        if (!porDocumento.isEmpty()) {
            String marcadores = String.join(",", porDocumento.keySet().stream().map(k -> "?").toList());
            jdbc.query("SELECT documento, categoria, identificador, trecho FROM silver.decisao_esaj_fundamento "
                            + "WHERE documento IN (" + marcadores + ") ORDER BY categoria, identificador",
                    rs -> {
                        porDocumento.get(rs.getString(1)).add(
                                new Fundamento(rs.getString(2), rs.getString(3), rs.getString(4)));
                    }, porDocumento.keySet().toArray());
        }

        List<AnaliseDecisoes.ResultadoVara> porVara = jdbc.query("""
                SELECT d.vara, min(d.comarca) AS comarca, count(*) AS decisoes,
                       count(*) FILTER (WHERE a.favorecido = 'polo_ativo') AS ativo,
                       count(*) FILTER (WHERE a.favorecido = 'polo_passivo') AS passivo,
                       count(*) FILTER (WHERE a.favorecido = 'ambos') AS parciais
                FROM silver.decisao_esaj d JOIN silver.decisao_esaj_analise a ON a.documento = d.documento
                WHERE a.favorecido <> 'nenhum' AND d.vara IS NOT NULL AND""" + FILTRO_TEMA + """
                GROUP BY d.vara, d.comarca ORDER BY decisoes DESC, d.vara LIMIT 15""",
                (rs, i) -> {
                    int n = rs.getInt("decisoes");
                    int a = rs.getInt("ativo");
                    int p = rs.getInt("passivo");
                    int pa = rs.getInt("parciais");
                    return new AnaliseDecisoes.ResultadoVara(rs.getString("vara"), rs.getString("comarca"), n, a, p,
                            pa, percentual(a + pa * 0.5, n));
                }, tema);

        return new AnaliseDecisoes(total, ativo, passivo, parciais, total - comResultado,
                percentual(ativo + parciais * 0.5, comResultado), percentual(passivo + parciais * 0.5, comResultado),
                teseAtivo, tesePassivo, todosFundamentos, new ArrayList<>(decisoes.values()), porVara);
    }

    private static Double percentual(double parte, int total) {
        if (total == 0) {
            return null;
        }
        return BigDecimal.valueOf(100.0 * parte / total).setScale(1, RoundingMode.HALF_UP).doubleValue();
    }
}
