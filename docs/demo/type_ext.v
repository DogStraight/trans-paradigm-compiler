type spi {
    master : input sclk, input miso, output mosi, output cs;
    slave  : invert master;
}

module top(
    input clk,
    spi.master spi_io
);
    // bind a driver to this type.role; its ports wire up automatically
    impl spi.master => spi_io;
endmodule
