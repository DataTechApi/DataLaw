package com.datatech.datalaw.entity.dto;

import java.time.LocalDate;
import java.util.List;

/**
 * Analysis of the rulings of a topic, extracted from the text of each TJSP first-instance ruling (e-SAJ).
 * Answers: which thesis wins, for whom and with which grounds.
 */
public record AnaliseDecisoes(
        int total,
        int favoraveisPoloAtivo,
        int favoraveisPoloPassivo,
        int parciais,
        int semJulgamentoDaTese,
        Double poloAtivoPct,
        Double poloPassivoPct,
        List<TeseVencedora> tesesQueFavorecemPoloAtivo,
        List<TeseVencedora> tesesQueFavorecemPoloPassivo,
        List<FundamentoCitado> fundamentos,
        List<Decisao> decisoes,
        List<ResultadoVara> porVara) {

    public boolean vazio() {
        return total == 0;
    }

    public List<FundamentoCitado> precedentes() {
        return fundamentos.stream().filter(f -> f.categoria().equals("precedente")).toList();
    }

    /** Ruling results of one court unit, computed from the analysed rulings. */
    public record ResultadoVara(String vara, String comarca, int decisoes, int poloAtivo, int poloPassivo,
                                int parciais, Double poloAtivoPct) {
    }

    public record TeseVencedora(String tese, String numeroProcesso, String resultado) {
    }

    public record FundamentoCitado(String categoria, String identificador, int citacoes,
                                   int comPoloAtivoVencedor, int comPoloPassivoVencedor) {
        public String categoriaRotulo() {
            return switch (categoria) {
                case "precedente" -> "Precedente";
                case "jurisprudencia" -> "Jurisprudência";
                case "legislacao" -> "Legislação";
                case "doutrina" -> "Doutrina";
                default -> categoria;
            };
        }
    }

    public record Fundamento(String categoria, String identificador, String trecho) {
    }

    public record Decisao(String numeroProcesso, String vara, String comarca, LocalDate data,
                          String poloAtivo, String poloPassivo, String tesePoloAtivo, String tesePoloPassivo,
                          String teseJulgador, String entendimento, String resultado, String favorecido,
                          String dispositivo, List<Fundamento> fundamentos) {

        public String resultadoRotulo() {
            return switch (resultado) {
                case "procedente" -> "Procedente";
                case "improcedente" -> "Improcedente";
                case "parcial" -> "Parcialmente procedente";
                case "extinto" -> "Extinto (tese não julgada)";
                case "homologado" -> "Acordo homologado";
                default -> "Resultado não identificado";
            };
        }

        public String favorecidoRotulo() {
            return switch (favorecido) {
                case "polo_ativo" -> "Favorável a " + rotulo(poloAtivo, "autor");
                case "polo_passivo" -> "Favorável a " + rotulo(poloPassivo, "réu");
                case "ambos" -> "Favorável em parte a cada lado";
                default -> "Sem vencedor quanto à tese";
            };
        }

        public String linkEsaj() {
            return "https://esaj.tjsp.jus.br/cjpg/pesquisar.do?tipoNumero=UNIFICADO&numeroDigitoAnoUnificado="
                    + numeroProcesso.substring(0, 15) + "&foroNumeroUnificado="
                    + numeroProcesso.substring(numeroProcesso.length() - 4)
                    + "&dadosConsulta.nuProcesso=" + numeroProcesso;
        }

        public List<Fundamento> fundamentosDa(String categoria) {
            return fundamentos.stream().filter(f -> f.categoria().equals(categoria)).toList();
        }

        private static String rotulo(String papel, String padrao) {
            return papel == null || papel.isBlank() ? padrao : papel.toLowerCase();
        }
    }
}
