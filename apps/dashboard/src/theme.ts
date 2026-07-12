import { createTheme } from "@mui/material/styles";

export const theme = createTheme({
  palette: {
    mode: "light",
    primary: {
      main: "#155e75"
    },
    secondary: {
      main: "#6b5b95"
    },
    warning: {
      main: "#b45309"
    },
    error: {
      main: "#b91c1c"
    },
    success: {
      main: "#047857"
    },
    background: {
      default: "#f7f9fb",
      paper: "#ffffff"
    }
  },
  shape: {
    borderRadius: 8
  },
  typography: {
    fontFamily:
      'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    h1: {
      fontSize: "1.6rem",
      fontWeight: 700
    },
    h2: {
      fontSize: "1.2rem",
      fontWeight: 700
    },
    h3: {
      fontSize: "1rem",
      fontWeight: 700
    },
    button: {
      textTransform: "none"
    }
  }
});

